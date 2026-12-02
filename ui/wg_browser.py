# -*- coding: utf-8 -*-
"""WG Local Player -- a selectable media browser.

Lists folders and media files (recordings show their EPG title). Each file
shows a watched mark (✓ / %). A "Continue watching" row at the top collects
half-finished items. YELLOW multi-selects like WG File Manager; GREEN plays the
selection as a playlist; BLUE deletes it; OK opens a folder / plays one file;
RED plays the whole folder; MENU opens Settings; 0 cycles the sort order.
"""
import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap, NumberActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.config import config

from ..constants import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS

_VID = tuple(e.lower() for e in VIDEO_EXTENSIONS)
_AUD = tuple(e.lower() for e in AUDIO_EXTENSIONS)
_MEDIA = _VID + _AUD


def _is_media(name):
    return os.path.splitext(name)[1].lower() in _MEDIA


def _start_dir():
    try:
        d = config.plugins.wglocalplayer.start_dir.value
    except Exception:
        d = ""
    for cand in (d, "/media/hdd/movie/", "/media/hdd/", "/media/", "/"):
        if cand and os.path.isdir(cand):
            return cand
    return "/"


def _sort_mode():
    try:
        return config.plugins.wglocalplayer.browse_sort.value
    except Exception:
        return "name"


def _clean_label(path):
    try:
        from ..player.nova.wg_recording import recording_title
        t = recording_title(path)
        if t:
            return t
    except Exception:
        pass
    return os.path.splitext(os.path.basename(path))[0]


def _watch_tag(path):
    """short watched mark for a row: "✓", "42%", "▶" or """ ""
    try:
        from ..player.nova.plugin_state import watched_text, position_info
        if watched_text(path).startswith(u"✓"):
            return u"✓"
        pos, total = position_info(path)
        if pos > 30 and total > 60:
            return u"%d%%" % min(99, pos * 100 // total)
        if pos > 30:
            return u"▶"
    except Exception:
        pass
    return u""


class WGLocalPlayerBrowser(Screen):
    skin = None

    def __init__(self, session):
        from ..player.nova.plugin_gridlist import scale_skin_xml, grow_skin_xml
        self.skin = scale_skin_xml(grow_skin_xml("""
        <screen name="WGLocalPlayerBrowser" position="center,center" size="1200,760" title="WG Local Player">
            <widget name="path" position="30,18" size="900,38" font="Regular;26" foregroundColor="#9BB4D0" transparent="1" />
            <widget name="status" position="930,18" size="240,38" font="Regular;26" halign="right" foregroundColor="#F2C230" transparent="1" />
            <widget name="list" position="30,70" size="1140,606" scrollbarMode="showOnDemand" itemHeight="46" font="Regular;30" />
            <eLabel position="30,688" size="1140,2" backgroundColor="#243244" />
            <widget name="hint" position="30,700" size="1140,44" font="Regular;20" foregroundColor="#7E93AD" transparent="1" />
        </screen>
        """, 1760, 1000))
        Screen.__init__(self, session)
        self.setTitle("WG Local Player")
        self._dir = _start_dir()
        self._prev_dir = self._dir
        self._mode = "dir"          # "dir" or "continue"
        self._entries = []
        self._selected = set()       # fast membership test
        self._order = []             # the queue: same paths, in the order marked (cross-folder)
        self._filter = ""           # live name filter (MENU > Search)
        self["list"] = MenuList([])
        self["path"] = Label(self._dir)
        self["status"] = Label("")
        self["hint"] = Label(
            "OK play/open   ·   YELLOW add to playlist (hold = all)   ·   1 playlist   ·   GREEN play playlist   ·   "
            "BLUE delete   ·   RED folder   ·   0 sort   ·   SUBTITLE/2 get subs   ·   MENU more…")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions",
             "InfobarSubtitleSelectionActions"],
            {
                "ok": self._ok, "cancel": self._back,
                "red": self._playFolder, "green": self._playSelected,
                "yellow": self._toggle, "yellowlong": self._selectAllOrClear,
                "blue": self._delete, "menu": self._actionsMenu,
                "subtitleselection": self._downloadSubs,     # SUBTITLE / TEXT button
                "up": self._up, "down": self._down,
                "left": self._pageUp, "right": self._pageDown,
            }, -1)
        # 0 = sort, 2 = download subtitles (a guaranteed binding for images whose
        # SUBTITLE button isn't mapped outside the infobar).
        self["numberactions"] = NumberActionMap(
            ["NumberActions"],
            {"0": self._cycleSort, "1": self._openPlaylist, "2": self._downloadSubs}, -1)
        self.onLayoutFinish.append(self._first)

    def _first(self):
        self._load(self._dir)
        self._updateLaunchCheck()

    def _updateLaunchCheck(self):
        """Quiet background check on launch; pop once per new version."""
        try:
            from ..plugin_update import notify_on_launch
            notify_on_launch(self.session, self._updatePop)
        except Exception:
            pass

    def _updatePop(self, res):
        """Launch notice: offer to install straight away (once per version)."""
        try:
            from .themed import MessageBox
            v = res.get("latest") or ""
            changes = res.get("changes") or []
            body = u"WG Local Player update available%s." % ((" (" + v + ")") if v else "")
            if changes:
                body += u"\n\nWhat's new:\n" + u"\n".join(u"• " + c for c in changes[:6])
            self.session.openWithCallback(
                self._updConfirm, MessageBox, body + u"\n\nInstall it now?",
                MessageBox.TYPE_YESNO, default=True)
        except Exception:
            pass

    # --- model ------------------------------------------------------------
    def _sorted_files(self, d, names):
        mode = _sort_mode()

        def _k(n):
            p = os.path.join(d, n)
            try:
                if mode == "date":
                    return -os.path.getmtime(p)
                if mode == "size":
                    return -os.path.getsize(p)
            except Exception:
                return 0.0
            return 0.0
        if mode in ("date", "size"):
            return sorted(names, key=_k)
        return sorted(names, key=lambda n: n.lower())

    def _scan(self, d):
        entries = []
        parent = os.path.dirname(d.rstrip("/"))
        if d not in ("/", "") and parent and os.path.isdir(parent):
            entries.append({"type": "parent", "path": parent + "/"})
        try:
            from ..player.nova.plugin_state import in_progress
            if in_progress(1):
                entries.append({"type": "continue"})
        except Exception:
            pass
        try:
            names = [n for n in os.listdir(d) if not n.startswith(".")]
        except Exception:
            names = []
        dirs = sorted([n for n in names if os.path.isdir(os.path.join(d, n))],
                      key=lambda n: n.lower())
        files = self._sorted_files(d, [n for n in names
                                       if os.path.isfile(os.path.join(d, n)) and _is_media(n)])
        flt = (self._filter or "").lower()
        for n in dirs:
            if flt and flt not in n.lower():
                continue
            entries.append({"type": "dir", "path": os.path.join(d, n) + "/", "label": n})
        for n in files:
            p = os.path.join(d, n)
            label = _clean_label(p)
            if flt and flt not in label.lower() and flt not in n.lower():
                continue
            entries.append({"type": "file", "path": p, "label": label})
        return entries

    def _scan_continue(self):
        from ..player.nova.plugin_state import in_progress
        entries = [{"type": "back"}]
        for url, _pos, _total, _ts in in_progress():
            if os.path.isfile(url):
                entries.append({"type": "file", "path": url, "label": _clean_label(url)})
        return entries

    def _row(self, e):
        t = e["type"]
        if t == "parent":
            return "[..]  Parent folder"
        if t == "back":
            return "[..]  Back"
        if t == "continue":
            return u"▶  Continue watching"
        if t == "dir":
            return "[>]   " + e["label"]
        mark = "[x] " if e["path"] in self._selected else "[ ] "
        row = mark + e["label"]
        tag = _watch_tag(e["path"])
        if tag:
            row += u"    · " + tag
        return row

    def _rebuild(self, index=None):
        if index is None:
            index = self["list"].getSelectionIndex() or 0
        self["list"].setList([self._row(e) for e in self._entries])
        if self._entries:
            self["list"].moveToIndex(max(0, min(index, len(self._entries) - 1)))
        n = len(self._selected)
        self["status"].setText(("%d in playlist" % n) if n else "")

    def _load(self, d, index=0, keep_filter=False):
        self._mode = "dir"
        if not keep_filter and d != self._dir:
            self._filter = ""                        # a new folder starts unfiltered
        self._dir = d
        self._entries = self._scan(d)
        self._rebuild(index)
        extra = ""
        if _sort_mode() != "name":
            extra += "    [sort: %s]" % _sort_mode()
        if self._filter:
            extra += "    [filter: %s]" % self._filter
        self["path"].setText(d + extra)
        try:
            config.plugins.wglocalplayer.start_dir.value = d
            config.plugins.wglocalplayer.start_dir.save()
        except Exception:
            pass

    def _load_continue(self):
        self._mode = "continue"
        self._entries = self._scan_continue()
        self._rebuild(0)
        self["path"].setText("Continue watching")

    def _cur(self):
        i = self["list"].getSelectionIndex()
        if i is None or i < 0 or i >= len(self._entries):
            return None
        return self._entries[i]

    # --- navigation -------------------------------------------------------
    def _up(self):
        self["list"].up()

    def _down(self):
        self["list"].down()

    def _pageUp(self):
        self["list"].pageUp()

    def _pageDown(self):
        self["list"].pageDown()

    def _back(self):
        if self._mode == "continue":
            self._load(self._prev_dir)
        else:
            self.close()

    def _cycleSort(self):
        order = ["name", "date", "size"]
        try:
            cur = config.plugins.wglocalplayer.browse_sort.value
            nxt = order[(order.index(cur) + 1) % len(order)]
            config.plugins.wglocalplayer.browse_sort.value = nxt
            config.plugins.wglocalplayer.browse_sort.save()
        except Exception:
            nxt = "name"
        if self._mode == "dir":
            self._load(self._dir, index=self["list"].getSelectionIndex() or 0)

    # --- actions ----------------------------------------------------------
    def _ok(self):
        e = self._cur()
        if not e:
            return
        t = e["type"]
        if t == "continue":
            self._prev_dir = self._dir
            self._load_continue()
        elif t == "back":
            self._load(self._prev_dir)
        elif t in ("parent", "dir"):
            self._load(e["path"])
        else:
            from ..wg_play import play_media
            play_media(self.session, e["path"])

    def _selectedFiles(self):
        return [e["path"] for e in self._entries
                if e["type"] == "file" and e["path"] in self._selected]

    # --- the playback queue (cross-folder) --------------------------------
    def _qadd(self, p):
        if p not in self._selected:
            self._selected.add(p)
            self._order.append(p)

    def _qremove(self, p):
        self._selected.discard(p)
        try:
            self._order.remove(p)
        except ValueError:
            pass

    def _play_paths(self, paths, start=0):
        """Play a list of files in order: videos via the playlist player,
        otherwise audio via the audio player (order is kept, never sorted)."""
        paths = [p for p in (paths or []) if p]
        if not paths:
            return
        vids = [p for p in paths if os.path.splitext(p)[1].lower() in _VID]
        auds = [p for p in paths if os.path.splitext(p)[1].lower() in _AUD]
        if vids:
            from ..player import play_playlist
            play_playlist(self.session, vids, start if 0 <= start < len(vids) else 0)
        elif auds:
            from .audio_player import AudioPlaylistPlayer
            self.session.open(AudioPlaylistPlayer, auds, 0, None)

    def _openPlaylist(self):
        if not self._order:
            self["status"].setText("Playlist empty — add files with YELLOW")
            return
        from .wg_playlist import WGQueueScreen
        self.session.openWithCallback(self._onPlaylist, WGQueueScreen, list(self._order))

    def _onPlaylist(self, result):
        if not result:
            return
        action, order = result
        self._order = [p for p in (order or []) if p]
        self._selected = set(self._order)
        self._rebuild()
        if action == "play":
            self._play_paths(self._order)

    def _toggle(self):
        e = self._cur()
        if not e or e["type"] != "file":
            return
        if e["path"] in self._selected:
            self._qremove(e["path"])
        else:
            self._qadd(e["path"])
        self._rebuild()
        self["list"].down()

    def _selectAllOrClear(self):
        files = [e["path"] for e in self._entries if e["type"] == "file"]
        if files and all(p in self._selected for p in files):
            for p in files:
                self._qremove(p)
        else:
            for p in files:
                self._qadd(p)
        self._rebuild()

    def _playSelected(self):
        # GREEN now plays the whole gathered playlist (across folders); if the
        # playlist is empty it falls back to the highlighted file.
        paths = list(self._order)
        if not paths:
            e = self._cur()
            if e and e["type"] == "file":
                paths = [e["path"]]
        self._play_paths(paths)

    def _playFolder(self):
        if self._mode != "dir" or not self._dir:
            return
        try:
            names = [n for n in os.listdir(self._dir) if not n.startswith(".")]
        except Exception:
            return
        if any(os.path.splitext(n)[1].lower() in _VID for n in names):
            from ..player import play_directory
            play_directory(self.session, self._dir)
            return
        tracks = sorted(os.path.join(self._dir, n) for n in names
                        if os.path.splitext(n)[1].lower() in _AUD)
        if tracks:
            from .audio_player import AudioPlaylistPlayer
            self.session.open(AudioPlaylistPlayer, tracks, 0, None)

    def _delete(self):
        paths = self._selectedFiles()
        if not paths:
            e = self._cur()
            if e and e["type"] == "file":
                paths = [e["path"]]
        if not paths:
            return
        trash = self._deleteMode() == "trash"
        if len(paths) > 1:
            msg = "Delete %d selected item(s)?" % len(paths)
        else:
            msg = "Delete this file?\n\n%s" % os.path.basename(paths[0])
        if trash:
            msg += "\n\nIt (and a recording's .meta/.ap/.sc/.cuts/.eit parts) moves to trash — you can restore it from MENU."
        else:
            msg += "\n\nA recording loses its .meta/.ap/.sc/.cuts/.eit parts too. This cannot be undone."
        from .themed import MessageBox
        self.session.openWithCallback(
            lambda yes: self._doDelete(paths) if yes else None,
            MessageBox, msg, MessageBox.TYPE_YESNO)

    def _deleteMode(self):
        try:
            return config.plugins.wglocalplayer.delete_mode.value
        except Exception:
            return "trash"

    def _doDelete(self, paths):
        failed = []
        if self._deleteMode() == "trash":
            from ..wg_trash import move_to_trash
            for p in paths:
                if not move_to_trash(p):
                    failed.append(p)                 # leave it — never silently wipe it
        else:
            from ..wg_play import delete_with_companions
            for p in paths:
                delete_with_companions(p)
        for p in paths:
            self._qremove(p)
        if failed:
            from .themed import MessageBox
            self.session.open(
                MessageBox,
                "Could not move %d file(s) to trash; they were left untouched." % len(failed),
                MessageBox.TYPE_INFO, timeout=6)
        idx = self["list"].getSelectionIndex() or 0
        if self._mode == "continue":
            self._load_continue()
        else:
            self._load(self._dir, index=idx)

    def _settings(self):
        from .wg_setup import WGLocalPlayerSetup
        self.session.open(WGLocalPlayerSetup)

    # --- actions menu (MENU) ---------------------------------------------
    def _actionsMenu(self):
        """A context menu so new actions don't each need their own button."""
        from .themed import ChoiceBox
        e = self._cur()
        is_file = bool(e and e["type"] == "file")
        items = []
        if self._order:
            items.append(("Playlist / queue… (%d)" % len(self._order), "queue"))
        if is_file:
            from ..player.nova.plugin_state import is_watched
            if is_watched(e["path"]):
                items.append(("Mark as unwatched", "unwatched"))
            else:
                items.append(("Mark as watched", "watched"))
            items.append(("File info", "info"))
            items.append(("Download subtitles", "subs"))
        vids_here = [e["path"] for e in self._entries
                     if e["type"] == "file" and os.path.splitext(e["path"])[1].lower() in _VID]
        if self._mode == "dir" and any(e["type"] == "file" for e in self._entries):
            items.append(("Poster view", "poster"))
        if self._mode == "dir":
            try:
                from .wg_series import looks_like_series
                if looks_like_series(vids_here):
                    items.append(("Resume series — next unwatched episode", "series"))
            except Exception:
                pass
        items.append(("Play all unwatched in this folder", "unwatched_all"))
        if self._filter:
            items.append(("Clear filter", "clearfilter"))
        else:
            items.append(("Search / filter", "filter"))
        # favourites (quick-jump folders)
        try:
            from ..player.nova.plugin_state import get_favorites
            favs = get_favorites()
        except Exception:
            favs = []
        if favs:
            items.append(("Favourites… (%d)" % len(favs), "favs"))
        if self._mode == "dir":
            if self._dir in favs:
                items.append(("Remove this folder from favourites", "unfav"))
            else:
                items.append(("Add this folder to favourites", "fav"))
        # sleep timer
        try:
            from ..wg_sleep import remaining_minutes
            rm = remaining_minutes()
        except Exception:
            rm = 0
        items.append((("Sleep timer (%d min left)" % rm) if rm else "Sleep timer…",
                      "sleep"))
        # trash (only when there is something to restore here)
        try:
            from ..wg_trash import list_trash
            n_trash = len(list_trash(self._dir)) if self._mode == "dir" else 0
        except Exception:
            n_trash = 0
        if n_trash:
            items.append(("Restore from trash… (%d)" % n_trash, "restore"))
            items.append(("Empty trash (%d)" % n_trash, "emptytrash"))
        # plugin updates (checks the private GitHub repo; blue is Delete here,
        # so this lives on the MENU)
        try:
            from ..plugin_update import can_update, last as _upd_last
            if can_update():
                _u = _upd_last()
                items.append((("Check for updates — update available"
                               if _u.get("available") else "Check for updates"),
                              "update"))
        except Exception:
            pass
        items.append(("Settings", "settings"))
        self.session.openWithCallback(self._onAction, ChoiceBox,
                                      title="More actions", list=items)

    def _onAction(self, choice):
        if not choice:
            return
        a = choice[1]
        if a == "queue":
            self._openPlaylist()
        elif a == "update":
            self._checkUpdate()
        elif a == "settings":
            self._settings()
        elif a == "filter":
            self._openFilter()
        elif a == "clearfilter":
            self._filter = ""
            self._load(self._dir, keep_filter=True)
        elif a == "unwatched_all":
            self._playUnwatched()
        elif a == "poster":
            self._openPoster()
        elif a == "series":
            self._resumeSeries()
        elif a == "favs":
            self._openFavorites()
        elif a == "fav":
            from ..player.nova.plugin_state import add_favorite
            add_favorite(self._dir)
        elif a == "unfav":
            from ..player.nova.plugin_state import remove_favorite
            remove_favorite(self._dir)
        elif a == "sleep":
            self._openSleep()
        elif a == "restore":
            self._openRestore()
        elif a == "emptytrash":
            self._emptyTrash()
        elif a in ("watched", "unwatched", "info", "subs"):
            e = self._cur()
            if not e or e["type"] != "file":
                return
            if a == "watched":
                from ..player.nova.plugin_state import mark_watched
                mark_watched(e["path"])
                self._load(self._dir, index=self["list"].getSelectionIndex() or 0,
                           keep_filter=True)
            elif a == "unwatched":
                from ..player.nova.plugin_state import mark_unwatched
                mark_unwatched(e["path"])
                self._load(self._dir, index=self["list"].getSelectionIndex() or 0,
                           keep_filter=True)
            elif a == "info":
                self._fileInfo(e["path"])
            elif a == "subs":
                self._downloadSubs()

    # --- plugin updates ---------------------------------------------------
    def _checkUpdate(self):
        """Ask GitHub (in a worker thread) whether a newer build exists."""
        import threading
        from .themed import MessageBox
        from ..plugin_update import check
        from ..player.nova.novaplay_thread import callInMainThread
        self._updBox = self.session.open(
            MessageBox, "Checking GitHub for WG Local Player updates…",
            MessageBox.TYPE_INFO)

        def _work():
            try:
                res = check(force=True)
            except Exception as e:
                res = {"error": str(e)[:120]}
            callInMainThread(self._updResult, res)

        threading.Thread(target=_work, name="wglp-update-check", daemon=True).start()

    def _updResult(self, res):
        # Close the "Checking…" box first, then show the result on the NEXT
        # main-thread tick. Opening a dialog while another is still closing
        # makes Enigma2 drop the new one -- that is why the install prompt
        # never appeared. Deferring one tick lets the close settle.
        self._upd_res = res or {}
        try:
            if getattr(self, "_updBox", None):
                self._updBox.close()
        except Exception:
            pass
        self._updBox = None
        try:
            from ..player.nova.novaplay_thread import callInMainThread
            callInMainThread(self._updShow)
        except Exception:
            self._updShow()

    def _updShow(self):
        from .themed import MessageBox
        res = getattr(self, "_upd_res", {}) or {}
        if res.get("error"):
            self.session.open(MessageBox, "Update check failed:\n%s" % res["error"],
                              MessageBox.TYPE_ERROR)
            return
        if not res.get("available"):
            self.session.open(MessageBox, "WG Local Player is up to date.",
                              MessageBox.TYPE_INFO, timeout=4)
            return
        changes = res.get("changes") or []
        inst, latest = (res.get("installed") or "")[:7], res.get("latest") or ""
        body = "An update is available."
        if latest:
            body += "  (%s → %s)" % (inst or "unknown", latest)
        if changes:
            body += "\n\nWhat's new:\n" + "\n".join(u"• " + c for c in changes[:8])
        self.session.openWithCallback(
            self._updConfirm, MessageBox, body + "\n\nInstall it now?",
            MessageBox.TYPE_YESNO, default=True)

    def _updConfirm(self, yes):
        if not yes:
            return
        from ..plugin_update import open_update
        open_update(self.session)

    # --- resume series (#7) ----------------------------------------------
    def _resumeSeries(self):
        vids = [e["path"] for e in self._entries
                if e["type"] == "file" and os.path.splitext(e["path"])[1].lower() in _VID]
        if not vids:
            return
        from .wg_series import next_unwatched
        ordered, idx = next_unwatched(vids)
        if not ordered:
            return
        from ..player import play_playlist
        play_playlist(self.session, ordered, idx)

    # --- poster view (#6) -------------------------------------------------
    def _openPoster(self):
        files = [e["path"] for e in self._entries if e["type"] == "file"]
        if not files:
            return
        from .wg_grid import WGLocalPlayerPoster
        self.session.open(WGLocalPlayerPoster, self._dir, files)

    # --- search / filter (#3) --------------------------------------------
    def _openFilter(self):
        try:
            from Screens.VirtualKeyBoard import VirtualKeyBoard
        except Exception:
            return
        self.session.openWithCallback(
            self._onFilter, VirtualKeyBoard,
            title="Filter this folder (blank = show all)", text=self._filter or "")

    def _onFilter(self, text):
        self._filter = (text or "").strip()
        self._load(self._dir, keep_filter=True)

    # --- favourites (#8) --------------------------------------------------
    def _openFavorites(self):
        from ..player.nova.plugin_state import get_favorites
        from .themed import ChoiceBox
        favs = get_favorites()
        if not favs:
            return
        items = [(p, p) for p in favs]
        self.session.openWithCallback(self._onFavorite, ChoiceBox,
                                      title="Go to favourite", list=items)

    def _onFavorite(self, choice):
        if not choice:
            return
        import os as _os
        d = choice[1]
        if _os.path.isdir(d):
            self._load(d if d.endswith("/") else d + "/")
        else:
            from ..player.nova.plugin_state import remove_favorite
            remove_favorite(d)                       # stale folder: drop it
            from .themed import MessageBox
            self.session.open(MessageBox, "That folder is gone; removed it.",
                              MessageBox.TYPE_INFO, timeout=4)

    # --- trash restore / empty (#9) --------------------------------------
    def _openRestore(self):
        from ..wg_trash import list_trash
        from .themed import ChoiceBox
        import time as _t
        items = []
        for it in list_trash(self._dir):
            when = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(it.get("ts", 0)))
            items.append(("%s   (%s)" % (it.get("label", "?"), when), it.get("id")))
        if not items:
            return
        self.session.openWithCallback(self._onRestore, ChoiceBox,
                                      title="Restore which item?", list=items)

    def _onRestore(self, choice):
        if not choice:
            return
        from ..wg_trash import restore
        restore(self._dir, choice[1])
        self._load(self._dir, index=self["list"].getSelectionIndex() or 0,
                   keep_filter=True)

    def _emptyTrash(self):
        from ..wg_trash import list_trash
        from .themed import MessageBox
        n = len(list_trash(self._dir))
        if not n:
            return
        self.session.openWithCallback(
            self._onEmptyTrash,
            MessageBox,
            "Permanently delete %d item(s) in the trash?\nThis cannot be undone." % n,
            MessageBox.TYPE_YESNO)

    def _onEmptyTrash(self, yes):
        if not yes:
            return
        from ..wg_trash import empty_trash
        empty_trash(self._dir)

    # --- sleep timer (#5) -------------------------------------------------
    def _openSleep(self):
        from .themed import ChoiceBox
        from ..wg_sleep import remaining_minutes
        items = [("Off", "0"), ("15 minutes", "15"), ("30 minutes", "30"),
                 ("45 minutes", "45"), ("60 minutes", "60"), ("90 minutes", "90"),
                 ("120 minutes", "120")]
        title = "Sleep timer"
        rm = remaining_minutes()
        if rm:
            title = "Sleep timer (%d min left)" % rm
        self.session.openWithCallback(self._onSleep, ChoiceBox,
                                      title=title, list=items)

    def _onSleep(self, choice):
        if not choice:
            return
        from ..wg_sleep import set_sleep, cancel
        try:
            mins = int(choice[1])
        except Exception:
            mins = 0
        from .themed import MessageBox
        if mins <= 0:
            cancel()
            self.session.open(MessageBox, "Sleep timer off.",
                              MessageBox.TYPE_INFO, timeout=3)
        else:
            set_sleep(self.session, mins)
            self.session.open(MessageBox,
                              "Box will go to standby in %d minutes." % mins,
                              MessageBox.TYPE_INFO, timeout=4)

    # --- play all unwatched (#4) -----------------------------------------
    def _playUnwatched(self):
        from ..player.nova.plugin_state import is_watched
        vids, auds = [], []
        for e in self._entries:
            if e["type"] != "file":
                continue
            p = e["path"]
            if is_watched(p):
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext in _VID:
                vids.append(p)
            elif ext in _AUD:
                auds.append(p)
        if vids:
            from ..player import play_playlist
            play_playlist(self.session, vids)
        elif auds:
            from .audio_player import AudioPlaylistPlayer
            self.session.open(AudioPlaylistPlayer, auds, 0, None)
        else:
            from .themed import MessageBox
            self.session.open(MessageBox, "Nothing unwatched here.",
                              MessageBox.TYPE_INFO, timeout=4)

    # --- file info (#10) --------------------------------------------------
    def _fileInfo(self, path):
        import time as _t
        lines = [_clean_label(path), ""]
        try:
            stt = os.stat(path)
            size_gb = stt.st_size / (1024.0 * 1024.0 * 1024.0)
            if size_gb >= 1:
                lines.append("Size: %.2f GB" % size_gb)
            else:
                lines.append("Size: %.0f MB" % (stt.st_size / (1024.0 * 1024.0)))
            lines.append("Modified: " + _t.strftime("%Y-%m-%d %H:%M",
                                                    _t.localtime(stt.st_mtime)))
        except Exception:
            pass
        try:
            from ..player.nova.plugin_state import position_info, watched_text
            pos, total = position_info(path)
            if total > 60:
                lines.append("Length: %d:%02d" % (total // 60, total % 60))
            wt = watched_text(path)
            if wt:
                lines.append("Status: " + wt)
        except Exception:
            pass
        bn = os.path.basename(path)
        if bn != os.path.basename(_clean_label(path)):
            lines.append("")
            lines.append("File: " + bn)
        from .themed import MessageBox
        self.session.open(MessageBox, "\n".join(lines),
                          MessageBox.TYPE_INFO, timeout=15)

    # --- subtitles --------------------------------------------------------
    def _downloadSubs(self):
        """Fetch online subtitles for the highlighted video (or the single
        selected one) and remember them so they load on the next play."""
        paths = self._selectedFiles()
        if len(paths) == 1:
            path = paths[0]
        else:
            e = self._cur()
            path = e["path"] if (e and e["type"] == "file") else None
        if not path or os.path.splitext(path)[1].lower() not in _VID:
            return                                   # videos only
        self._subs_path = path
        from .themed import ChoiceBox
        self.session.openWithCallback(
            self._subsProvider, ChoiceBox,
            title="Download subtitles for:\n%s" % _clean_label(path),
            list=[("SubSource", "subsource"),
                  ("SubDL", "subdl"),
                  ("OpenSubtitles", "opensubtitles")])

    def _subsProvider(self, choice):
        if not choice:
            return
        provider = choice[1]
        path = getattr(self, "_subs_path", None)
        if not path:
            return
        try:
            from ..player.nova.plugin_state import _get_config
            from ..player.nova.novaplay_subtitles import NovaOnlineSubsScreen
        except Exception:
            return
        api_key = str(_get_config(provider + "_api_key", "") or "")
        self.session.openWithCallback(
            self._subsPicked, NovaOnlineSubsScreen,
            _clean_label(path), path, provider, api_key)

    def _subsPicked(self, sub_path=None):
        path = getattr(self, "_subs_path", None)
        if not sub_path or not path:
            return
        try:
            from ..player.nova.novaplay_subtitles import to_srt, remember_subtitle
            try:
                sub_path = to_srt(sub_path)          # .ass/.vtt/.sub -> .srt
            except Exception:
                pass
            if sub_path and os.path.exists(sub_path):
                remember_subtitle(path, sub_path, 0)  # auto-loads next play
                from .themed import MessageBox
                self.session.open(
                    MessageBox,
                    "Subtitle saved. It will load when you play:\n\n%s"
                    % _clean_label(path),
                    MessageBox.TYPE_INFO, timeout=5)
        except Exception:
            pass
