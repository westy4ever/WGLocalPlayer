# -*- coding: utf-8 -*-
"""WG Local Player -- update from inside the plugin.

The installer (install_wglp.sh) writes the installed commit to
installed_commit.txt and installs /usr/bin/wglp-update. This module asks
GitHub (the repo is private: it uses the token in /etc/wgplayer_github_token,
the same one WG Media Player uses) for the newest commit on main and what
changed since, and installs an update by running the updater with
--no-restart in the OpenATV Console (Enigma2 is restarted afterwards from the
plugin -- the installer's own restart would stop the Console that runs it).

    check(force=False)  -> {"available", "installed", "latest", "changes": [...], "error"}
                           (force=True asks GitHub now; blocking -- call from a thread)
    last()              -> the cached result, no network
    open_update(session, on_done=None)  -> run the updater, then offer a restart
"""
import json
import os
import subprocess
import time

REPO = "westy4ever/WGLocalPlayer"
BRANCH = "main"
TOKEN_FILES = ("/etc/wgplayer_github_token", "/etc/novaplay_github_token")
UPDATER = "/usr/bin/wglp-update"
_CACHE = "/tmp/wglp_update_check.json"
EVERY = 10 * 60          # callers that don't force reuse a recent check


def _here():
    return os.path.dirname(os.path.abspath(__file__))


def installed():
    try:
        with open(os.path.join(_here(), "installed_commit.txt")) as f:
            return f.read().strip()
    except Exception:
        return ""


def _token():
    for p in TOKEN_FILES:
        try:
            with open(p) as f:
                t = f.read().strip()
                if t:
                    return t
        except Exception:
            pass
    return ""


def _api(path):
    url = "https://api.github.com/repos/%s/%s" % (REPO, path)
    hdr = ["Accept: application/vnd.github+json", "User-Agent: WGLocalPlayer"]
    tok = _token()
    if tok:
        hdr.append("Authorization: Bearer " + tok)
    cmd = ["curl", "-fsSL", "--max-time", "15"]
    for h in hdr:
        cmd += ["-H", h]
    try:
        out = subprocess.check_output(cmd + [url], stderr=subprocess.STDOUT)
    except OSError:                       # no curl: wget
        cmd = ["wget", "-q", "-T", "15", "-O", "-"]
        for h in hdr:
            cmd += ["--header=" + h]
        out = subprocess.check_output(cmd + [url], stderr=subprocess.STDOUT)
    return json.loads(out.decode("utf-8", "replace"))


def _first_line(msg):
    return (msg or "").strip().split("\n")[0][:110]


def last():
    try:
        with open(_CACHE) as f:
            return json.load(f)
    except Exception:
        return {}


PUBLIC_JSON = "https://raw.githubusercontent.com/westy4ever/wglocalplayer/main/latest.json"


def _plugin_version():
    try:
        from Plugins.Extensions.WGLocalPlayer import __version__
        return __version__
    except Exception:
        return ""


def _vtuple(v):
    import re
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def _check_public():
    """Version check against the public releases repo -- no token, no error."""
    res = {"ts": int(time.time()), "installed": _plugin_version(), "latest": "",
           "available": False, "changes": [], "error": "", "channel": "public"}
    try:
        cmd = ["curl", "-fsSL", "--max-time", "15", PUBLIC_JSON]
        try:
            out = subprocess.check_output(cmd, stderr=subprocess.STDOUT)
        except OSError:
            out = subprocess.check_output(["wget", "-q", "-T", "15", "-O", "-", PUBLIC_JSON],
                                          stderr=subprocess.STDOUT)
        data = json.loads(out.decode("utf-8", "replace"))
        res["latest"] = str(data.get("version", ""))
        notes = data.get("notes") or []
        if not isinstance(notes, list):
            notes = [notes]
        res["changes"] = [str(n)[:110] for n in notes][:15]
        if res["latest"] and _vtuple(res["latest"]) > _vtuple(res["installed"]):
            res["available"] = True
    except Exception:
        res["error"] = "Could not reach the update server (no internet?)"
    return res


def check(force=False):
    if not _token():
        return _check_public()
    res = last()
    if not force and res and time.time() - res.get("ts", 0) < EVERY and res.get("installed") == installed():
        return res
    inst = installed()
    res = {"ts": int(time.time()), "installed": inst, "latest": "", "available": False,
           "changes": [], "error": ""}
    try:
        recent = _api("commits?sha=%s&per_page=3" % BRANCH) or []
        head = recent[0] if recent else {}
        res["recent"] = [_first_line(c.get("commit", {}).get("message")) for c in recent]
        sha = head.get("sha", "")
        res["latest"] = sha[:7]
        if inst and sha.startswith(inst):
            pass
        elif inst:
            cmp_ = _api("compare/%s...%s" % (inst, sha))
            commits = cmp_.get("commits") or []
            res["changes"] = [_first_line(c.get("commit", {}).get("message")) for c in commits][::-1][:15]
            res["available"] = bool(commits)
        else:
            # installed before the plugin kept track: offer the newest change
            res["changes"] = [_first_line(head.get("commit", {}).get("message"))]
            res["available"] = True
    except subprocess.CalledProcessError as e:
        out = (e.output or b"").decode("utf-8", "replace")
        res["error"] = "GitHub refused (token missing or expired?)" if "40" in out or e.returncode == 22 else out[:120]
    except Exception as e:
        res["error"] = str(e)[:120]
    if not res["error"]:
        try:
            with open(_CACHE, "w") as f:
                json.dump(res, f)
        except Exception:
            pass
    try:
        from .player.nova.plugin_common import my_log
        my_log("WGLP update check: installed {} latest {} -> {}{}".format(
            inst or "?", res["latest"] or "?", "available" if res["available"] else "up to date",
            (" (" + res["error"] + ")") if res["error"] else ""))
    except Exception:
        pass
    return res


_SEEN = "/etc/enigma2/wglocalplayer_update_seen"


def _seen():
    try:
        with open(_SEEN) as f:
            return f.read().strip()
    except Exception:
        return ""


def mark_seen(latest):
    try:
        with open(_SEEN, "w") as f:
            f.write((latest or "").strip())
    except Exception:
        pass


def notify_on_launch(session, make_pop):
    """Quiet background check at plugin launch. If an update is available and
    we have not already popped for this exact build, call make_pop(res) on the
    UI thread -- so the notice shows once per new version, never on every
    launch. The check is throttled (check() reuses a result <10 min old) and
    runs in a worker thread, so it never blocks the UI."""
    import threading

    def _work():
        try:
            res = check(force=False)
        except Exception:
            return
        latest = res.get("latest") or ""
        if res.get("available") and latest and latest != _seen():
            def _show():
                try:
                    make_pop(res)
                finally:
                    mark_seen(latest)
            try:
                from .player.nova.novaplay_thread import callInMainThread
                callInMainThread(_show)
            except Exception:
                pass

    threading.Thread(target=_work, name="wglp-update-notify", daemon=True).start()


def installed_when():
    """when this build was installed ("" when unknown)"""
    try:
        return time.strftime("%d %b %Y", time.localtime(os.path.getmtime(
            os.path.join(_here(), "installed_commit.txt"))))
    except Exception:
        return ""


def _updater_cmd():
    """The updater to run: the installed /usr/bin one, else the copy bundled
    in the plugin folder (so it works however the plugin was installed)."""
    if os.path.exists(UPDATER):
        return UPDATER
    local = os.path.join(_here(), "wglp-update")
    if os.path.exists(local):
        # self-heal: drop it into /usr/bin so later checks find it directly
        try:
            import shutil
            shutil.copy(local, UPDATER)
            os.chmod(UPDATER, 0o755)
            return UPDATER
        except Exception:
            return "sh " + local
    return ""


def can_update():
    return bool(_updater_cmd())


def open_update(session, on_done=None):
    """Run the updater (--no-restart so the Console that runs it survives) in
    OpenATV's Console screen, then offer to restart Enigma2."""
    from Screens.Console import Console
    from .player.nova.novaplay_choice import NovaMessageBox

    cmd = _updater_cmd()
    if not cmd:
        session.open(NovaMessageBox,
                     u"The updater is not available on this box.",
                     NovaMessageBox.TYPE_ERROR)
        if on_done:
            on_done("failed")
        return

    def _done(*args):
        try:
            os.remove(_CACHE)
        except Exception:
            pass

        def _restart(yes):
            if yes:
                from Screens.Standby import TryQuitMainloop
                session.open(TryQuitMainloop, 3)
            if on_done:
                on_done("done")

        session.openWithCallback(
            _restart, NovaMessageBox,
            u"WG Local Player update finished.\n\nIf it installed, restart "
            u"Enigma2 now to load the new version?",
            NovaMessageBox.TYPE_YESNO, default=True)

    session.openWithCallback(_done, Console, title="WG Local Player — updating",
                             cmdlist=[cmd + " --no-restart"], closeOnSuccess=False)
