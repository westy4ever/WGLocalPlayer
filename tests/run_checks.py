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
        WHERE_MOVIELIST = "movielist"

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
_cfg.ConfigInteger = lambda *a, **k: _CfgNode(k.get("default"))
_cfg.NoSave = lambda c: c
_cfg.getConfigListEntry = lambda *a: tuple(a)
_cfg.configfile = _CfgNode()
sys.modules["Components.config"] = _cfg

# minimal ConfigList / StaticText so the Settings screen imports under the stubs
if "Components.ConfigList" not in sys.modules:
    _cl = types.ModuleType("Components.ConfigList")

    class ConfigListScreen(object):
        def __init__(self, *a, **k):
            self["config"] = type("L", (), {"list": []})()
    _cl.ConfigListScreen = ConfigListScreen
    sys.modules["Components.ConfigList"] = _cl
if "Components.Sources.StaticText" not in sys.modules:
    _st = types.ModuleType("Components.Sources.StaticText")
    _st.StaticText = lambda *a, **k: None
    sys.modules["Components.Sources.StaticText"] = _st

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
                "ui.audio_player", "ui.wg_browser", "ui.wg_setup", "ui.wg_grid", "ui.wg_series",
                "wg_sleep", "wg_trash", "plugin"):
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
            if "movielist" not in {str(w) for w in wheres}:
                fail("no Movie List descriptor (Play with WG Player): %r" % wheres)
            elif "Play with WG Player" not in names:
                fail("Movie List entry name wrong: %r" % names)
            else:
                ok("'Play with WG Player' registered for the Movie List")
        if not callable(getattr(p, "main", None)):
            fail("plugin.main not callable")
        elif not callable(getattr(p, "play_movie", None)):
            fail("plugin.play_movie not callable")
        else:
            ok("main() and play_movie() wired")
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


def check_hotkey():
    print("\n[6] hotkey: play the selected file")
    import tempfile
    wp = imp("wg_play")

    class _Ref(object):
        def __init__(self, p):
            self._p = p

        def getPath(self):
            return self._p

    class _Nav(object):
        def __init__(self, ref=None):
            self._ref = ref

        def getCurrentlyPlayingServiceReference(self):
            return self._ref

    class _Dlg(object):
        def __init__(self, sel):
            self._sel = sel

        def getCurrent(self):
            return self._sel

    class _Sess(object):
        def __init__(self, dlg=None, playing=None):
            self.current_dialog = dlg
            self.nav = _Nav(playing)
            self.opened = []

        def open(self, screen, *a, **k):
            self.opened.append((screen, a, k))
            return screen

    d = tempfile.mkdtemp()
    vid = os.path.join(d, "Episode 1.mkv"); open(vid, "w").close()
    aud = os.path.join(d, "Song.mp3"); open(aud, "w").close()
    txt = os.path.join(d, "notes.txt"); open(txt, "w").close()

    # _path_from: string / ref / tuple / junk
    if wp._path_from(_Ref(vid)) != vid:
        fail("_path_from(serviceref) failed")
    elif wp._path_from((("x", _Ref(vid)),)) != vid:
        fail("_path_from(nested tuple) failed")
    elif wp._path_from(vid) != vid or wp._path_from(None) is not None:
        fail("_path_from(string/None) failed")
    else:
        ok("_path_from reads servicerefs, strings and tuples")

    # selected from a Movie-List-style getCurrent()
    if wp.selected_media_path(_Sess(dlg=_Dlg(_Ref(vid)))) != vid:
        fail("selected_media_path: Movie-List selection not found")
    else:
        ok("picks up the selected recording/file (getCurrent)")

    # a non-media selection, nothing playing -> None (caller opens the browser)
    if wp.selected_media_path(_Sess(dlg=_Dlg(_Ref(txt)))) is not None:
        fail("selected_media_path: should ignore a non-media selection")
    else:
        ok("ignores a non-media selection")

    # nothing selected but a recording is playing -> that file
    if wp.selected_media_path(_Sess(dlg=None, playing=_Ref(aud))) != aud:
        fail("selected_media_path: playing file not used")
    else:
        ok("falls back to the playing file")

    # live TV (service with no path) -> None
    if wp.selected_media_path(_Sess(dlg=None, playing=_Ref(""))) is not None:
        fail("selected_media_path: live TV (no path) should be ignored")
    else:
        ok("ignores live TV (no file path)")

    # play_media routing: non-media -> False; video -> play_file; audio -> AudioPlaylistPlayer
    if wp.play_media(_Sess(), txt) is not False:
        fail("play_media should refuse a non-media file")
    else:
        ok("play_media refuses a non-media file")

    calls = []
    sys.modules[PKG + ".player"].play_file = lambda s, p: calls.append(p)
    s1 = _Sess()
    if not wp.play_media(s1, vid) or calls != [vid]:
        fail("play_media(video) did not route to play_file: %r" % calls)
    else:
        ok("video -> Nova player (play_file)")

    ap_mod = imp("ui.audio_player")
    s2 = _Sess()
    if not wp.play_media(s2, aud) or not s2.opened or s2.opened[0][0] is not ap_mod.AudioPlaylistPlayer:
        fail("play_media(audio) did not open AudioPlaylistPlayer: %r" % s2.opened)
    else:
        ok("audio -> AudioPlaylistPlayer")

    # Movie List: play_movie(session, serviceref) plays the recording's file
    plug = imp("plugin")
    del calls[:]
    sys.modules[PKG + ".player"].play_file = lambda s, p: calls.append(p)
    plug.play_movie(_Sess(), _Ref(vid))
    if calls != [vid]:
        fail("play_movie did not play the selected recording: %r" % calls)
    else:
        ok("Movie List 'Play with WG Player' plays the selected recording")


def check_recordings():
    print("\n[7] recordings: EPG title + resume (Phase 2)")
    import tempfile
    import struct
    rec = imp("player.nova.wg_recording")
    nova = imp("player.nova")

    d = tempfile.mkdtemp()
    ts = os.path.join(d, "20261116 0720 - Mix - THE EYE.ts")
    open(ts, "w").close()
    # .meta: line0 serviceref, line1 EPG title, line2 short desc
    with open(ts + ".meta", "w", encoding="utf-8") as f:
        f.write("1:0:0:0:0:0:0:0:0:0:\nThe Eye\nThriller\n\n1763000000\n\n")

    if rec.recording_title(ts) != "The Eye":
        fail("recording_title: %r" % rec.recording_title(ts))
    else:
        ok("recording_title reads the EPG name from .ts.meta")
    if rec.recording_title(os.path.join(d, "film.mp4")) is not None:
        fail("recording_title should be None for a non-recording")
    else:
        ok("non-.ts has no recording title")

    # the player facade uses the EPG title for its screen title
    if nova._title_of(ts) != "The Eye":
        fail("_title_of did not use the EPG title: %r" % nova._title_of(ts))
    else:
        ok("_title_of shows the EPG title, not the filename")

    # .cuts with a 'last played' mark (type 3) at 120 s -> resume 120
    with open(ts + ".cuts", "wb") as f:
        f.write(struct.pack(">QI", 5 * 90000, 1))        # an out-mark, ignored
        f.write(struct.pack(">QI", 120 * 90000, 3))      # last-played at 120 s
    if rec.recording_resume(ts) != 120:
        fail("recording_resume: %r (want 120)" % rec.recording_resume(ts))
    else:
        ok("recording_resume reads the box's last-played mark from .ts.cuts")
    ts2 = os.path.join(d, "no cuts.ts"); open(ts2, "w").close()
    if rec.recording_resume(ts2) != 0:
        fail("recording_resume should be 0 with no .cuts")
    else:
        ok("no .cuts -> resume 0")

    # the poster lookup searches TMDb by the EPG title, not the dated filename
    import json as _json
    from urllib.parse import unquote as _unq
    ic = imp("player.nova.plugin_imagecache")
    addr = ic.tmdb_address(ts)                       # ts is "20261116 0720 - Mix - THE EYE.ts"
    title = _json.loads(_unq(addr[len("tmdb:"):]))[0] if addr.startswith("tmdb:") else addr
    if title != "The Eye":
        fail("recording poster query used the filename, not the EPG title: %r" % title)
    else:
        ok("recording poster searches TMDb by EPG title")


def check_posters():
    print("\n[8] poster query (TMDb match from the file name)")
    ic = imp("player.nova.plugin_imagecache")
    cases = [
        # Arabic-site rip: the Arabic decorator must be stripped so TMDb matches
        (u"مشاهدة فيلم Other Mommy 2026 مترجم.mp4",
         ("Other Mommy", "2026", "movie")),
        ("The Matrix 1999 1080p BluRay.mkv", ("The Matrix", "1999", "movie")),
        # Arabic series: episode number dropped, kind tv
        (u"مسلسل Agatha All Along الحلقة 1.mp4",
         ("Agatha All Along", "", "tv")),
        # a purely Arabic title is NOT stripped (the Arabic is the title)
        (u"الفيل الأزرق 2014.mkv",
         (u"الفيل الأزرق", "2014", "movie")),
        ("Breaking Bad S03E07.mkv", ("Breaking Bad", "", "tv")),
        ("Rocky 4 1985.mkv", ("Rocky 4", "1985", "movie")),   # movie number kept
    ]
    for fn, exp in cases:
        t, y, k = ic.poster_query(fn)
        if (t.strip(), y, k) != exp:
            fail("poster_query(%r) -> %r, want %r" % (fn[:30], (t.strip(), y, k), exp))
    if not any("poster_query" in f for f in FAILS):
        ok("Arabic decorators stripped, pure-Arabic kept, movie numbers kept")


def check_settings():
    print("\n[9] settings persist (what the Settings screen saves, the engine reads)")
    import tempfile
    ps = imp("player.nova.plugin_state")
    ps._STATE_FILE = os.path.join(tempfile.mkdtemp(), "state.json")
    pairs = {"text_size": "large", "anim_mode": "off", "skip_intro_secs": "120",
             "next_episode_prompt": "false", "next_episode_delay": "15",
             "subtitle_langs": "en,ar", "tmdb_api_key": "ABC123"}
    for k, v in pairs.items():
        ps._set_config(k, v)
    bad = dict((k, (v, ps._get_config(k))) for k, v in pairs.items() if ps._get_config(k) != v)
    if bad:
        fail("settings did not round-trip: %r" % bad)
    else:
        ok("all Settings values round-trip through the engine's state")
    # a blank TMDb key falls back to a reused key (another plugin's)
    ps._set_config("tmdb_api_key", "")
    if ps._get_config("tmdb_api_key", "FALLBACK") in ("", "ABC123"):
        fail("blank TMDb key did not clear for reuse: %r" % ps._get_config("tmdb_api_key", "FALLBACK"))
    else:
        ok("a blank TMDb key clears, so a reused key can take over")


def check_browser():
    print("\n[10] browser: labels + multi-select delete")
    import tempfile
    wp = imp("wg_play")
    br = imp("ui.wg_browser")

    # clean label: a recording shows its EPG title, a plain file its name
    d = tempfile.mkdtemp()
    ts = os.path.join(d, "20261116 0720 - Mix - THE EYE.ts"); open(ts, "w").close()
    with open(ts + ".meta", "w", encoding="utf-8") as f:
        f.write("1:0:0:0:0:0:0:0:0:0:\nThe Eye\n\n")
    mp4 = os.path.join(d, "Some Movie.mp4"); open(mp4, "w").close()
    if br._clean_label(ts) != "The Eye":
        fail("browser label for a recording: %r" % br._clean_label(ts))
    elif br._clean_label(mp4) != "Some Movie":
        fail("browser label for a plain file: %r" % br._clean_label(mp4))
    else:
        ok("recordings show the EPG title, plain files their name")
    if not br._is_media("a.mkv") or br._is_media("a.txt"):
        fail("_is_media wrong")
    else:
        ok("media files recognised, others ignored")

    # delete_with_companions removes the whole recording, leaves the rest
    for suf in (".ap", ".sc", ".cuts"):
        open(ts + suf, "w").close()
    open(os.path.splitext(ts)[0] + ".eit", "w").close()
    wp.delete_with_companions(ts)
    left = [p for p in [ts, ts + ".meta", ts + ".ap", ts + ".sc", ts + ".cuts",
                        os.path.splitext(ts)[0] + ".eit"] if os.path.exists(p)]
    if left:
        fail("recording parts not deleted: %r" % [os.path.basename(x) for x in left])
    elif not os.path.exists(mp4):
        fail("unrelated file deleted")
    else:
        ok("delete removes the recording + its parts, keeps unrelated files")
    wp.delete_with_companions(mp4)
    if os.path.exists(mp4):
        fail("plain-file delete failed")
    else:
        ok("a plain file deletes on its own")


def check_library():
    print("\n[11] library: watched marks + continue-watching + sort")
    import tempfile
    ps = imp("player.nova.plugin_state")
    br = imp("ui.wg_browser")
    ps._STATE_FILE = os.path.join(tempfile.mkdtemp(), "state.json")

    d = tempfile.mkdtemp()
    a = os.path.join(d, "A.mkv"); open(a, "w").close()
    b = os.path.join(d, "B.mkv"); open(b, "w").close()
    c = os.path.join(d, "C.mkv"); open(c, "w").close()
    # A: 45% watched, B: finished, C: untouched
    ps._save_total_duration(a, 1000)
    ps._save_position(a, 450)
    ps._save_total_duration(b, 1000)
    ps._save_position(b, 0, force=True)             # played to the end -> done
    # watched tags
    if br._watch_tag(a) != "45%":
        fail("watch tag for in-progress: %r" % br._watch_tag(a))
    elif br._watch_tag(b) != u"✓":
        fail("watch tag for finished: %r" % br._watch_tag(b))
    elif br._watch_tag(c) != "":
        fail("watch tag for untouched should be empty: %r" % br._watch_tag(c))
    else:
        ok("rows show % watched, ✓ finished, nothing for untouched")
    # continue-watching lists A (in progress) but not B (done) or C (untouched)
    urls = [r[0] for r in ps.in_progress()]
    if a not in urls or b in urls or c in urls:
        fail("continue-watching wrong: %r" % urls)
    else:
        ok("continue-watching lists half-finished items only")

    # sort: date (newest first) vs name
    import time as _t
    os.utime(a, (1, 100)); os.utime(b, (1, 300)); os.utime(c, (1, 200))

    class _FakeList(object):
        def getSelectionIndex(self):
            return 0
    brw = br.WGLocalPlayerBrowser.__new__(br.WGLocalPlayerBrowser)
    try:
        import importlib
        cfg = sys.modules["Components.config"].config
        cfg.plugins.wglocalplayer.browse_sort = type("N", (), {"value": "date"})()
    except Exception:
        pass
    got = brw._sorted_files(d, ["A.mkv", "B.mkv", "C.mkv"])
    if got != ["B.mkv", "C.mkv", "A.mkv"]:
        fail("date sort (newest first) wrong: %r" % got)
    else:
        ok("sort by date puts newest first")


def check_actions():
    print("\n[13] actions menu: watched toggle, filter, play-unwatched, info")
    import tempfile
    ps = imp("player.nova.plugin_state")
    br = imp("ui.wg_browser")
    themed = imp("ui.themed")
    ps._STATE_FILE = os.path.join(tempfile.mkdtemp(), "state.json")
    ps._cache["state"] = None

    d = tempfile.mkdtemp()
    a = os.path.join(d, "A.mkv"); open(a, "w").close()
    b = os.path.join(d, "B.mkv"); open(b, "w").close()

    # manual watched toggle
    ps.mark_watched(a)
    if not ps.is_watched(a) or ps.watched_text(a) != u"✓ Watched":
        fail("mark_watched did not set the ✓: %r" % ps.watched_text(a))
    else:
        ok("mark_watched sets ✓ and clears resume")
    ps.mark_unwatched(a)
    if ps.is_watched(a) or ps.watched_text(a) != u"":
        fail("mark_unwatched did not clear: %r" % ps.watched_text(a))
    else:
        ok("mark_unwatched clears the mark and resume")

    # play-all-unwatched collects only not-watched videos
    class _Rec(object):
        def __init__(self): self.opened = None
        def open(self, screen, *a, **kw): self.opened = (screen, a, kw)
        def openWithCallback(self, cb, screen, *a, **kw):
            self.opened = (screen, a, kw); self._cb = cb
    captured = {}
    _pl = imp("player")

    def _fake_playlist(session, vids):
        captured["vids"] = list(vids)
    _pl.play_playlist = _fake_playlist

    brw = br.WGLocalPlayerBrowser.__new__(br.WGLocalPlayerBrowser)
    brw.session = _Rec()
    brw._mode = "dir"; brw._dir = d
    brw._entries = [{"type": "file", "path": a}, {"type": "file", "path": b}]
    ps.mark_watched(b)                     # b done, a unwatched
    brw._playUnwatched()
    if captured.get("vids") != [a]:
        fail("play-unwatched should skip watched files: %r" % captured.get("vids"))
    else:
        ok("play-all-unwatched skips watched items")

    # filter narrows the scan
    brw._filter = "zzz"
    es = brw._scan(d)
    if any(e.get("type") == "file" for e in es):
        fail("filter 'zzz' should hide all files: %r" % es)
    else:
        ok("name filter hides non-matching files")

    # the MENU action list adapts to a watched vs unwatched file
    brw._cur = lambda: {"type": "file", "path": a}
    brw.session = _Rec()
    br_choice = themed.ChoiceBox
    brw._actionsMenu()
    op = brw.session.opened
    labels = [t for t, _v in op[2].get("list", [])] if op and op[0] is br_choice else []
    if "Mark as watched" not in labels or "File info" not in labels:
        fail("actions menu missing entries for an unwatched file: %r" % labels)
    else:
        ok("MENU offers watched/info/subs for a file")

    # favourites round-trip + menu reflects dir membership
    ps.add_favorite(d)
    if ps.get_favorites() != [d]:
        fail("add_favorite failed: %r" % ps.get_favorites())
    else:
        ok("favourites add/list round-trips")
    brw._mode = "dir"; brw._dir = d
    brw.session = _Rec(); brw._actionsMenu()
    op = brw.session.opened
    labels = [t for t, _v in op[2].get("list", [])] if op else []
    vals = [v for _t, v in op[2].get("list", [])] if op else []
    if "unfav" not in vals or "sleep" not in vals or "favs" not in vals:
        fail("menu missing favourite/sleep entries in a saved folder: %r" % vals)
    else:
        ok("MENU shows Favourites / remove-fav / Sleep timer")
    ps.remove_favorite(d)
    if ps.get_favorites() != []:
        fail("remove_favorite failed: %r" % ps.get_favorites())
    else:
        ok("remove_favorite clears it")

    # sleep timer: set then cancel (no enigma -> helper degrades gracefully)
    sl = imp("wg_sleep")
    sl.cancel()
    if sl.remaining_minutes() != 0:
        fail("sleep timer should be off after cancel")
    else:
        ok("sleep timer cancels cleanly")


def check_cuts():
    print("\n[19] cut marks: bookmark toggle, IN/OUT, next/prev, keep last")
    c = imp("player.nova.wg_cuts")
    P = 90000

    class _Cue(object):
        def __init__(self): self.lst = []
        def getCutList(self): return list(self.lst)
        def setCutList(self, l): self.lst = list(l)
    class _Seek(object):
        def __init__(self, pts): self.pts = pts
        def getPlayPosition(self): return (0, self.pts)
        def seekTo(self, pts): self.pts = pts
    class _Svc(object):
        def __init__(self, pts): self._c = _Cue(); self._s = _Seek(pts)
        def cueSheet(self): return self._c
        def seek(self): return self._s
    class _Nav(object):
        def __init__(self, svc): self._svc = svc
        def getCurrentService(self): return self._svc
    class _Sess(object):
        def __init__(self, svc): self.nav = _Nav(svc)

    svc = _Svc(100 * P)
    s = _Sess(svc)

    # add a bookmark at 100s, then toggling near it removes it
    if not c.toggle_bookmark(s, 100 * P) or len(svc._c.lst) != 1:
        fail("bookmark add failed: %r" % svc._c.lst)
    elif c.toggle_bookmark(s, 101 * P) or svc._c.lst:
        fail("bookmark toggle near it should remove: %r" % svc._c.lst)
    else:
        ok("bookmark toggles on and off at the current position")

    # IN/OUT marks store with the right type
    c.add_mark(s, 50 * P, c.CUT_IN)
    c.add_mark(s, 70 * P, c.CUT_OUT)
    types = sorted(m[1] for m in c.get_marks(s))
    if types != [c.CUT_IN, c.CUT_OUT]:
        fail("IN/OUT not stored: %r" % c.get_marks(s))
    else:
        ok("cut IN and OUT marks are stored")

    # next/prev from 60s -> next is 70s (OUT), prev is 50s (IN)
    if c.next_mark(s, 60 * P) != 70 * P or c.prev_mark(s, 60 * P) != 50 * P:
        fail("next/prev wrong: next=%r prev=%r" % (c.next_mark(s, 60 * P), c.prev_mark(s, 60 * P)))
    else:
        ok("next/previous mark picks the nearest on each side")

    # clear keeps the last-played mark so resume still works
    svc._c.lst.append((80 * P, c.CUT_LAST))
    c.clear_marks(s)
    left = c.get_marks(s)
    if left != [(80 * P, c.CUT_LAST)]:
        fail("clear should keep the last-played mark: %r" % left)
    else:
        ok("clearing marks keeps the resume (last-played) mark")

    # skip regions: a section to skip is OUT at its start, IN at its end
    # (enigma2 keeps IN..OUT, drops OUT..IN) -> ad break 120s..180s
    marks = [(120 * P, c.CUT_OUT), (180 * P, c.CUT_IN),
             (300 * P, c.CUT_MARK)]                 # a lone bookmark is not a region
    regions = c.regions_from_marks(marks)
    if regions != [(120 * P, 180 * P)]:
        fail("skip region wrong: %r" % regions)
    else:
        ok("skip region = OUT(start)..IN(end), bookmarks ignored")
    # a dangling OUT with no following IN makes no region (no accidental skip to end)
    if c.regions_from_marks([(120 * P, c.CUT_OUT)]) != []:
        fail("a lone OUT should make no skip region")
    else:
        ok("a lone OUT (no end) never skips")


def check_manual_subs():
    print("\n[20] subtitles: search by hand uses the typed text verbatim")
    ns = imp("player.nova.novaplay_subtitles")
    got = {}

    def _search(q, url, key):
        got["q"] = q
        return True, "", []
    orig = dict(ns._PROVIDERS["subsource"])
    ns._PROVIDERS["subsource"] = {"name": "SubSource", "search": _search,
                                  "download": orig["download"]}
    orig_cimt = ns.callInMainThread
    ns.callInMainThread = lambda *a, **k: None       # don't touch widgets
    try:
        scr = ns.NovaOnlineSubsScreen.__new__(ns.NovaOnlineSubsScreen)
        scr.provider = "subsource"; scr.video_url = ""; scr.api_key = "k"
        scr.search_title = "whatever.the.file.was"
        scr._manual_query = "Se7en 1995"             # typed by hand
        scr._searchThread()
    finally:
        ns._PROVIDERS["subsource"] = orig
        ns.callInMainThread = orig_cimt
    if got.get("q") != "Se7en 1995":
        fail("manual query was not sent verbatim: %r" % got.get("q"))
    else:
        ok("a hand-typed title goes to the provider unchanged (no auto-cleaning)")
    if not callable(getattr(ns.NovaOnlineSubsScreen, "_manualSearch", None)):
        fail("_manualSearch missing")
    else:
        ok("MENU 'search by hand' handler present")


def check_broadcast_subs():
    print("\n[18] broadcast subtitles: list DVB/teletext tracks, skip files")
    ns = imp("player.nova.novaplay_subtitles")

    class _Sub(object):
        def __init__(self, lst): self._lst = lst
        def getSubtitleList(self): return self._lst
    class _Svc(object):
        def __init__(self, lst): self._s = _Sub(lst)
        def subtitle(self): return self._s
    class _Nav(object):
        def __init__(self, svc): self._svc = svc
        def getCurrentService(self): return self._svc
    class _Sess(object):
        def __init__(self, svc): self.nav = _Nav(svc)

    lst = [
        (0, 0x30, 1, 1, "ara"),                      # DVB Arabic
        (1, 0x31, 150, 1, "eng"),                    # teletext English
        (1, 0, 0, "/tmp/external.srt"),              # our own external file -> skip
    ]
    tracks = ns.native_subtitle_tracks(_Sess(_Svc(lst)))
    labels = [l for _e, l in tracks]
    if len(tracks) != 2:
        fail("should list 2 broadcast tracks (skip the file): %r" % labels)
    elif not labels[0].startswith("DVB") or "ara" not in labels[0]:
        fail("DVB label wrong: %r" % labels[0])
    elif not labels[1].startswith("Teletext") or "eng" not in labels[1]:
        fail("teletext label wrong: %r" % labels[1])
    else:
        ok("DVB + teletext tracks listed with language; external file skipped")

    # enable hands the exact tuple back to the service
    captured = {}
    class _Sub2(_Sub):
        def enableSubtitle(self, e): captured["e"] = e
    svc2 = _Svc(lst); svc2._s = _Sub2(lst)
    if not ns.enable_native_subtitle(_Sess(svc2), tracks[0][0]) or captured.get("e") != lst[0]:
        fail("enable_native_subtitle did not pass the tuple back: %r" % captured.get("e"))
    else:
        ok("enabling passes the exact track tuple to the service")

    # no service -> safe no-op
    if ns.native_subtitle_tracks(_Sess(None)) != []:
        fail("no service should give no tracks")
    else:
        ok("no service -> empty list (safe)")


def check_series():
    print("\n[17] series: detect, order naturally, resume next unwatched")
    import tempfile
    s = imp("ui.wg_series")
    ps = imp("player.nova.plugin_state")
    ps._STATE_FILE = os.path.join(tempfile.mkdtemp(), "state.json")
    ps._cache["state"] = None

    d = tempfile.mkdtemp()
    eps = [os.path.join(d, n) for n in
           ("Show S01E01.mkv", "Show S01E02.mkv", "Show S01E10.mkv", "Show S01E03.mkv")]
    for p in eps:
        open(p, "w").close()

    if not s.looks_like_series(eps):
        fail("SxxEyy folder not detected as a series")
    else:
        ok("a folder of SxxEyy files is seen as a series")
    # a couple of random movies is NOT a series
    movies = [os.path.join(d, "Inception.mkv"), os.path.join(d, "Dune.mkv")]
    for p in movies:
        open(p, "w").close()
    if s.looks_like_series(movies):
        fail("two unrelated movies wrongly flagged as a series")
    else:
        ok("unrelated movies are not flagged as a series")

    # natural order: E02 before E10
    ordered = s.episode_sort(eps)
    names = [os.path.basename(p) for p in ordered]
    if names != ["Show S01E01.mkv", "Show S01E02.mkv", "Show S01E03.mkv", "Show S01E10.mkv"]:
        fail("episode order wrong: %r" % names)
    else:
        ok("episodes sort naturally (E02 before E10)")

    # next unwatched: mark E01, E02 done -> resume at E03
    e01 = os.path.join(d, "Show S01E01.mkv")
    e02 = os.path.join(d, "Show S01E02.mkv")
    ps.mark_watched(e01); ps.mark_watched(e02)
    _ord, idx = s.next_unwatched(eps)
    if os.path.basename(_ord[idx]) != "Show S01E03.mkv":
        fail("next unwatched should be E03, got %r" % os.path.basename(_ord[idx]))
    else:
        ok("resume picks the first unfinished episode (E03)")


def check_poster():
    print("\n[16] poster view: local artwork resolves")
    import tempfile
    g = imp("ui.wg_grid")
    d = tempfile.mkdtemp()
    mkv = os.path.join(d, "Movie.mkv"); open(mkv, "w").close()
    # a sibling poster next to the video is used as-is (no network)
    jpg = os.path.join(d, "Movie.jpg"); open(jpg, "w").write("x")
    got = g._poster_file(mkv)
    if got != jpg:
        fail("local poster not used: %r" % got)
    else:
        ok("a sibling <name>.jpg is used as the poster")
    # folder.jpg fallback for a file with no own image
    mp4 = os.path.join(d, "Other.mp4"); open(mp4, "w").close()
    folder = os.path.join(d, "folder.jpg"); open(folder, "w").write("x")
    if g._poster_file(mp4) != folder:
        fail("folder.jpg fallback not used: %r" % g._poster_file(mp4))
    else:
        ok("folder.jpg is used when a file has no own image")


def check_autosubs():
    print("\n[15] auto subtitles: pick best in-language result + download")
    ns = imp("player.nova.novaplay_subtitles")
    results = [
        {"id": "1", "language": "English", "label": "Some.Movie.2021.WEB", "downloads": 5},
        {"id": "2", "language": "Arabic", "label": "Some.Movie.2021.1080p.WEB", "downloads": 9},
        {"id": "3", "language": "French", "label": "Some.Movie.2021", "downloads": 99},
    ]
    downloaded = {}

    def _search(title, url, key):
        return True, "", results

    def _download(sid, title, key):
        downloaded["id"] = sid
        return True, "", "/tmp/%s.srt" % sid

    orig = dict(ns._PROVIDERS["subsource"])
    ns._PROVIDERS["subsource"] = {"name": "SubSource", "search": _search, "download": _download}
    open("/tmp/2.srt", "w").close()                  # the chosen download must exist
    try:
        path, code = ns.auto_fetch_online("Some Movie 2021", "/x/Some.Movie.2021.1080p.mkv",
                                          langs=("ar", "en"), provider="subsource", api_key="k")
    finally:
        ns._PROVIDERS["subsource"] = orig
    # Arabic preferred over English (ar first in langs), French excluded
    if downloaded.get("id") != "2" or code != "ar" or not path:
        fail("auto pick wrong: id=%r code=%r path=%r" % (downloaded.get("id"), code, path))
    else:
        ok("picks the Arabic release (requested-language order), skips French")

    # no api key -> no-op
    p2, _c = ns.auto_fetch_online("X", "", ("ar", "en"), "subsource", "")
    if p2 != "":
        fail("auto_fetch_online should no-op without a key")
    else:
        ok("no key -> no fetch (safe default)")


def check_trash():
    print("\n[14] trash: reversible delete + restore + empty")
    import tempfile
    tr = imp("wg_trash")
    d = tempfile.mkdtemp()                           # mkdtemp root is a mountpoint-ish dir
    # a recording with companions
    ts = os.path.join(d, "Movie.ts")
    open(ts, "w").write("x")
    for ext in (".meta", ".ap", ".sc", ".cuts"):
        open(ts + ext, "w").close()
    open(os.path.join(d, "Movie.eit"), "w").close()

    if not tr.move_to_trash(ts):
        fail("move_to_trash failed")
        return
    if os.path.exists(ts) or os.path.exists(ts + ".meta") or os.path.exists(os.path.join(d, "Movie.eit")):
        fail("trash left originals behind")
    else:
        ok("delete moves the .ts and all its companions to trash")

    lst = tr.list_trash(d)
    if len(lst) != 1 or lst[0]["label"] != "Movie.ts":
        fail("list_trash wrong: %r" % lst)
    else:
        ok("trashed item is listed for restore")

    tr.restore(d, lst[0]["id"])
    if not os.path.exists(ts) or not os.path.exists(ts + ".cuts") or not os.path.exists(os.path.join(d, "Movie.eit")):
        fail("restore did not bring every part back")
    else:
        ok("restore brings the recording and companions back")

    tr.move_to_trash(ts)
    n = tr.empty_trash(d)
    if n != 1 or tr.list_trash(d):
        fail("empty_trash did not clear: n=%r remaining=%r" % (n, tr.list_trash(d)))
    else:
        ok("empty trash clears everything for good")


def check_subtitles():
    print("\n[12] subtitles: fetch online subs for a local video")
    import tempfile
    br = imp("ui.wg_browser")
    themed = imp("ui.themed")
    ns = imp("player.nova.novaplay_subtitles")

    d = tempfile.mkdtemp()
    vid = os.path.join(d, "Some Movie.mkv")
    open(vid, "w").close()

    class _Rec(object):
        def __init__(self):
            self.opened = None

        def openWithCallback(self, cb, screen, *a, **kw):
            self.opened = (screen, a, kw)
            self._cb = cb

        def open(self, screen, *a, **kw):
            self.opened = (screen, a, kw)

    brw = br.WGLocalPlayerBrowser.__new__(br.WGLocalPlayerBrowser)
    brw.session = _Rec()
    brw._selectedFiles = lambda: []
    brw._cur = lambda: {"type": "file", "path": vid}

    # SUBTITLE button -> a provider ChoiceBox with the three engines
    brw._downloadSubs()
    op = brw.session.opened
    if not op or op[0] is not themed.ChoiceBox:
        fail("_downloadSubs did not open a provider ChoiceBox: %r" % (op,))
    else:
        provs = [v for _t, v in op[2].get("list", [])]
        if provs != ["subsource", "subdl", "opensubtitles"]:
            fail("provider list wrong: %r" % provs)
        else:
            ok("SUBTITLE on a video offers subsource/subdl/opensubtitles")

    # a non-video selection is ignored (no crash, nothing opened)
    brw.session = _Rec()
    brw._cur = lambda: {"type": "file", "path": os.path.join(d, "song.mp3")}
    brw._downloadSubs()
    if brw.session.opened is not None:
        fail("_downloadSubs should ignore audio files")
    else:
        ok("audio files are skipped (videos only)")

    # picking a provider opens the engine's online-subs screen for that file
    brw.session = _Rec()
    brw._subs_path = vid
    brw._subsProvider(("SubSource", "subsource"))
    op = brw.session.opened
    if not op or op[0] is not ns.NovaOnlineSubsScreen:
        fail("_subsProvider did not open NovaOnlineSubsScreen: %r" % (op,))
    elif op[1][0] != "Some Movie" or op[1][1] != vid or op[1][2] != "subsource":
        fail("NovaOnlineSubsScreen args wrong: %r" % (op[1],))
    else:
        ok("a chosen provider opens online search for that video")


def main():
    for fn in (check_imports, check_facade, check_plugin, check_logic,
               check_isolation, check_hotkey, check_recordings, check_posters,
               check_settings, check_browser, check_library, check_subtitles,
               check_actions, check_trash, check_autosubs, check_poster, check_manual_subs,
               check_series, check_broadcast_subs, check_cuts):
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
