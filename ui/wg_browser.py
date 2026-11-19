# -*- coding: utf-8 -*-
"""WG Local Player -- a selectable media browser.

Lists folders and media files (recordings show their EPG title, not the raw
file name). YELLOW toggles a multi-selection like WG File Manager; GREEN plays
the selection as a playlist; BLUE deletes it (recordings lose their companion
parts too). OK opens a folder or plays one file; RED plays the whole folder;
MENU opens Settings.
"""
import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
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


def _clean_label(path):
    try:
        from ..player.nova.wg_recording import recording_title
        t = recording_title(path)
        if t:
            return t
    except Exception:
        pass
    return os.path.splitext(os.path.basename(path))[0]


class WGLocalPlayerBrowser(Screen):
    skin = None   # set in __init__ (scaled)

    def __init__(self, session):
        from ..player.nova.plugin_gridlist import scale_skin_xml
        self.skin = scale_skin_xml("""
        <screen name="WGLocalPlayerBrowser" position="center,center" size="1200,760" title="WG Local Player">
            <widget name="path" position="30,18" size="900,38" font="Regular;26" foregroundColor="#9BB4D0" transparent="1" />
            <widget name="status" position="930,18" size="240,38" font="Regular;26" halign="right" foregroundColor="#F2C230" transparent="1" />
            <widget name="list" position="30,70" size="1140,606" scrollbarMode="showOnDemand" itemHeight="46" font="Regular;30" />
            <eLabel position="30,688" size="1140,2" backgroundColor="#243244" />
            <widget name="hint" position="30,700" size="1140,44" font="Regular;20" foregroundColor="#7E93AD" transparent="1" />
        </screen>
        """)
        Screen.__init__(self, session)
        self.setTitle("WG Local Player")
        self._dir = _start_dir()
        self._entries = []
        self._selected = set()
        self["list"] = MenuList([])
        self["path"] = Label(self._dir)
        self["status"] = Label("")
        self["hint"] = Label(
            "OK play/open   ·   YELLOW multi-select (hold = all)   ·   "
            "GREEN play selected   ·   BLUE delete   ·   RED folder   ·   MENU settings")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"],
            {
                "ok": self._ok,
                "cancel": self.close,
                "red": self._playFolder,
                "green": self._playSelected,
                "yellow": self._toggle,
                "yellowlong": self._selectAllOrClear,
                "blue": self._delete,
                "menu": self._settings,
                "up": self._up,
                "down": self._down,
                "left": self._pageUp,
                "right": self._pageDown,
            }, -1)
        self.onLayoutFinish.append(self._first)

    def _first(self):
        self._load(self._dir)

    # --- directory model --------------------------------------------------
    def _scan(self, d):
        entries = []
        parent = os.path.dirname(d.rstrip("/"))
        if d not in ("/", "") and parent and os.path.isdir(parent):
            entries.append({"type": "parent", "path": parent + "/"})
        try:
            names = sorted(os.listdir(d), key=lambda n: n.lower())
        except Exception:
            names = []
        for n in names:
            if n.startswith("."):
                continue
            p = os.path.join(d, n)
            if os.path.isdir(p):
                entries.append({"type": "dir", "path": p + "/", "label": n})
        for n in names:
            if n.startswith("."):
                continue
            p = os.path.join(d, n)
            if os.path.isfile(p) and _is_media(n):
                entries.append({"type": "file", "path": p, "label": _clean_label(p)})
        return entries

    def _row(self, e):
        if e["type"] == "parent":
            return "[..]  Parent folder"
        if e["type"] == "dir":
            return "[>]   " + e["label"]
        mark = "[x] " if e["path"] in self._selected else "[ ] "
        return mark + e["label"]

    def _rebuild(self, index=None):
        if index is None:
            index = self["list"].getSelectionIndex() or 0
        self["list"].setList([self._row(e) for e in self._entries])
        if self._entries:
            self["list"].moveToIndex(max(0, min(index, len(self._entries) - 1)))
        n = len(self._selected)
        self["status"].setText(("%d selected" % n) if n else "")

    def _load(self, d, index=0):
        self._dir = d
        self._entries = self._scan(d)
        self._rebuild(index)
        self["path"].setText(d)
        try:
            config.plugins.wglocalplayer.start_dir.value = d
            config.plugins.wglocalplayer.start_dir.save()
        except Exception:
            pass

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

    # --- actions ----------------------------------------------------------
    def _ok(self):
        e = self._cur()
        if not e:
            return
        if e["type"] in ("parent", "dir"):
            self._load(e["path"])
        else:
            from ..wg_play import play_media
            play_media(self.session, e["path"])

    def _selectedFiles(self):
        return [e["path"] for e in self._entries
                if e["type"] == "file" and e["path"] in self._selected]

    def _toggle(self):
        e = self._cur()
        if not e or e["type"] != "file":
            return
        if e["path"] in self._selected:
            self._selected.discard(e["path"])
        else:
            self._selected.add(e["path"])
        self._rebuild()
        self["list"].down()            # advance, so you can tick a run quickly

    def _selectAllOrClear(self):
        files = [e["path"] for e in self._entries if e["type"] == "file"]
        if files and all(p in self._selected for p in files):
            self._selected.difference_update(files)
        else:
            self._selected.update(files)
        self._rebuild()

    def _playSelected(self):
        paths = self._selectedFiles()
        if not paths:
            e = self._cur()
            if e and e["type"] == "file":
                paths = [e["path"]]
        if not paths:
            return
        vids = [p for p in paths if os.path.splitext(p)[1].lower() in _VID]
        auds = [p for p in paths if os.path.splitext(p)[1].lower() in _AUD]
        if vids:
            from ..player import play_playlist
            play_playlist(self.session, vids)
        elif auds:
            from .audio_player import AudioPlaylistPlayer
            self.session.open(AudioPlaylistPlayer, auds, 0, None)

    def _playFolder(self):
        if not self._dir:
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
        if len(paths) > 1:
            msg = "Delete %d selected item(s)?" % len(paths)
        else:
            msg = "Delete this file?\n\n%s" % os.path.basename(paths[0])
        msg += "\n\nA recording loses its .meta/.ap/.sc/.cuts/.eit parts too. This cannot be undone."
        from .themed import MessageBox
        self.session.openWithCallback(
            lambda yes: self._doDelete(paths) if yes else None,
            MessageBox, msg, MessageBox.TYPE_YESNO)

    def _doDelete(self, paths):
        from ..wg_play import delete_with_companions
        for p in paths:
            delete_with_companions(p)
        self._selected.difference_update(paths)
        self._load(self._dir, index=self["list"].getSelectionIndex() or 0)

    def _settings(self):
        from .wg_setup import WGLocalPlayerSetup
        self.session.open(WGLocalPlayerSetup)
