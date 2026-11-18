#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WG Local Player checks -- run on a PC before pushing (not on the box):

    python3 tests/run_checks.py

1. every module imports with Enigma2 faked (catches a bad import / typo)
2. the player facade exposes play_file / play_playlist / play_directory
3. plugin.Plugins() returns descriptors and main() is wired
4. small logic checks (is_video, folder order, local candidates)
5. isolation: state / cache / log / config all live under the plugin's OWN
   wglocalplayer namespace, never wgfilemanager / wgmediaplayer

Exit code 0 = all passed, 1 = something failed.
"""
from __future__ import print_function
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e2stubs                                      # noqa: E402  (fakes Enigma2)

REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(REPO))
PKG = os.path.basename(REPO)                        # "wglocalplayer" here, "WGLocalPlayer" on the box

# a couple of stubs the player facade / plugin need that e2stubs may not define
if "Plugins.Plugin" not in sys.modules:
    m = types.ModuleType("Plugins.Plugin")

    class PluginDescriptor(object):
        WHERE_PLUGINMENU = "pluginmenu"
        WHERE_EXTENSIONSMENU = "extensionsmenu"

        def __init__(self, **kw):
            self.__dict__.update(kw)
    m.PluginDescriptor = PluginDescriptor
    sys.modules["Plugins.Plugin"] = m
    sys.modules.setdefault("Plugins", types.ModuleType("Plugins"))

# a functional-enough Components.config so _setup_config() can create its subsection
# (the box has the real one; the shared stub stores config.plugins as a bare string)
_cfg = types.ModuleType("Components.config")


class _CfgNode(object):
    def __init__(self, v=None):
        self.value = v

    def save(self):
        pass


class _Plugins(object):
    pass


class _Config(object):
    def __init__(self):
        self.plugins = _Plugins()


_cfg.config = _Config()
_cfg.ConfigSubsection = lambda *a, **k: _Plugins()
_cfg.ConfigSelection = lambda *a, **k: _CfgNode(k.get("default"))
_cfg.ConfigYesNo = lambda *a, **k: _CfgNode(k.get("default"))
_cfg.ConfigText = lambda *a, **k: _CfgNode(k.get("default"))
sys.modules["Components.config"] = _cfg

FAILS = []


def fail(msg):
    FAILS.append(msg); print("  FAIL  " + msg)


def ok(msg):
    print("  ok    " + msg)


def imp(name):
    full = PKG + "." + name
    __import__(full)
    return sys.modules[full]


def check_imports():
    print("\n[1] imports")
    folder = os.path.join(REPO, "player", "nova")
    mods = sorted(f[:-3] for f in os.listdir(folder)
                  if f.endswith(".py") and f != "__init__.py")
    for mod in mods:
        try:
            imp("player.nova." + mod)
        except Exception as e:
            fail("import player/nova/%s.py: %s" % (mod, e)); continue
    for mod in ("constants", "utils.logging_config", "player", "ui.themed",
                "ui.audio_player", "ui.wg_browser", "plugin"):
        try:
            imp(mod)
        except Exception as e:
            fail("import %s: %s" % (mod, e))
    if not FAILS:
        ok("every module imported (%d nova + support)" % len(mods))


def check_facade():
    print("\n[2] player facade")
    try:
        pl = imp("player")
        for fn in ("play_file", "play_playlist", "play_directory"):
            if not callable(getattr(pl, fn, None)):
                fail("player.%s missing" % fn)
        if not FAILS:
            ok("play_file / play_playlist / play_directory exported")
    except Exception as e:
        fail("facade: %s" % e)


def check_plugin():
    print("\n[3] plugin wiring")
    try:
        p = imp("plugin")
        descs = p.Plugins()
        if not descs:
            fail("Plugins() returned nothing")
        else:
            names = {getattr(d, "name", "") for d in descs}
            wheres = {getattr(d, "where", "") for d in descs}
            if "WG Local Player" not in names:
                fail("descriptor name wrong: %r" % names)
            elif "extensionsmenu" not in {str(w) for w in wheres}:
                fail("no extensions-menu descriptor (needed for Hotkey): %r" % wheres)
            else:
                ok("Plugins() -> %d descriptors, incl. extensions-menu (hotkey-assignable)" % len(descs))
        if not callable(getattr(p, "main", None)):
            fail("plugin.main not callable")
        else:
            ok("main() wired to open the browser")
    except Exception as e:
        fail("plugin: %s" % e)


def check_logic():
    print("\n[4] logic")
    import tempfile
    nova = imp("player.nova")
    expect = [("a.mkv", True), ("b.mp3", False), ("c.txt", False)]
    for name, want in expect:
        if nova.is_video(name) != want:
            fail("is_video(%s) != %s" % (name, want))
    # natural order: E2 before E10
    d = tempfile.mkdtemp()
    for n in ("Show E10.mkv", "Show E2.mkv", "Show E1.mkv", "note.txt"):
        open(os.path.join(d, n), "w").close()
    got = [os.path.basename(p) for p in nova.folder_videos(d)]
    if got != ["Show E1.mkv", "Show E2.mkv", "Show E10.mkv"]:
        fail("folder_videos natural order: %r" % got)
    else:
        ok("folder episodes in natural order (E2 before E10)")
    cands = nova.local_candidates("/x/a.mkv")
    if not cands or any(len(c) != 4 or c[3] is not False for c in cands):
        fail("local_candidates shape wrong: %r" % cands)
    else:
        ok("local candidates built (not proxied)")


def check_isolation():
    print("\n[5] isolation from the other WG plugins")
    st = imp("player.nova.plugin_state")
    checks = {
        "state file": (getattr(st, "_STATE_FILE", ""), "/etc/enigma2/wglocalplayer.json"),
        "own keys file": (getattr(st, "_OWN_KEYS_FILE", ""), "/etc/enigma2/wglocalplayer_api_keys.conf"),
    }
    for label, (got, want) in checks.items():
        if got != want:
            fail("%s: %r (want %r)" % (label, got, want))
        else:
            ok("%s -> %s" % (label, want))
    ic = imp("player.nova.plugin_imagecache")
    if getattr(ic, "CACHE_DIR", "") != "/tmp/wglp_posters":
        fail("poster cache not isolated: %r" % getattr(ic, "CACHE_DIR", ""))
    else:
        ok("poster cache -> /tmp/wglp_posters")
    lc = imp("utils.logging_config")
    if getattr(lc, "DEFAULT_LOG_FILE", "") != "/tmp/wglocalplayer.log":
        fail("log file not isolated: %r" % getattr(lc, "DEFAULT_LOG_FILE", ""))
    else:
        ok("log file -> /tmp/wglocalplayer.log")


def main():
    for fn in (check_imports, check_facade, check_plugin, check_logic, check_isolation):
        try:
            fn()
        except Exception as e:
            import traceback
            fail("%s crashed: %s" % (fn.__name__, e))
            traceback.print_exc()
    print("\n" + ("ALL PASSED" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
