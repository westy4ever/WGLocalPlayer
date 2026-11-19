# -*- coding: utf-8 -*-
"""WG Local Player -- a simple media browser that launches playback.

Lists folders and media files; OK opens a folder or plays a file (video ->
the Nova player + the folder as its episodes; audio -> the audio player with
the folder as its playlist). RED plays the whole folder as a series.
"""
import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.FileList import FileList
from Components.config import config

from ..constants import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS
from ..player.nova.plugin_gridlist import scale_skin_xml

_MEDIA_EXT = tuple(e.lower() for e in (VIDEO_EXTENSIONS + AUDIO_EXTENSIONS))
# FileList matchingPattern: case-insensitive, any of our media extensions
_PATTERN = r"(?i)^.*\.(%s)$" % "|".join(e.lstrip(".") for e in _MEDIA_EXT)


def _start_dir():
    try:
        d = config.plugins.wglocalplayer.start_dir.value
    except Exception:
        d = ""
    for cand in (d, "/media/", "/media/hdd/", "/media/usb/", "/"):
        if cand and os.path.isdir(cand):
            return cand
    return "/"


class WGLocalPlayerBrowser(Screen):
    skin = scale_skin_xml("""
    <screen name="WGLocalPlayerBrowser" position="center,center" size="1200,760" title="WG Local Player">
        <widget name="path" position="30,20" size="1140,40" font="Regular;28" foregroundColor="#9BB4D0" transparent="1" />
        <widget name="list" position="30,74" size="1140,604" scrollbarMode="showOnDemand" itemHeight="44" font="Regular;30" />
        <eLabel position="30,690" size="1140,2" backgroundColor="#243244" />
        <widget name="hint" position="30,706" size="1140,34" font="Regular;24" foregroundColor="#7E93AD" transparent="1" />
    </screen>
    """)

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle("WG Local Player")
        start = _start_dir()
        self["list"] = FileList(start, matchingPattern=_PATTERN,
                                showDirectories=True, showFiles=True, useServiceRef=False)
        self["path"] = Label(start)
        self["hint"] = Label("OK open/play   RED play folder   YELLOW delete   MENU settings   EXIT close")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions"],
            {
                "ok": self._ok,
                "cancel": self.close,
                "red": self._playFolder,
                "green": self._ok,
                "yellow": self._delete,
                "menu": self._settings,
                "up": self._up,
                "down": self._down,
                "left": self._left,
                "right": self._right,
            }, -1)

    # --- navigation -------------------------------------------------------
    def _refreshPath(self):
        try:
            self["path"].setText(self["list"].getCurrentDirectory() or "")
        except Exception:
            pass

    def _up(self):
        self["list"].up(); self._refreshPath()

    def _down(self):
        self["list"].down(); self._refreshPath()

    def _left(self):
        self["list"].pageUp(); self._refreshPath()

    def _right(self):
        self["list"].pageDown(); self._refreshPath()

    # --- selection helpers ------------------------------------------------
    def _selectedPath(self):
        """full path of the current file, or None for a directory / '..'"""
        try:
            if self["list"].canDescent():
                return None
            name = self["list"].getFilename()
            if not name:
                return None
            if os.path.isabs(name):
                return name
            d = self["list"].getCurrentDirectory() or ""
            return os.path.join(d, name)
        except Exception:
            return None

    # --- actions ----------------------------------------------------------
    def _ok(self):
        try:
            if self["list"].canDescent():
                self["list"].descent()
                self._refreshPath()
                d = self["list"].getCurrentDirectory()
                if d:
                    try:
                        config.plugins.wglocalplayer.start_dir.value = d
                        config.plugins.wglocalplayer.start_dir.save()
                    except Exception:
                        pass
                return
        except Exception:
            return
        path = self._selectedPath()
        if path and os.path.isfile(path):
            self._play(path)

    def _play(self, path):
        from ..wg_play import play_media
        play_media(self.session, path)

    def _playFolder(self):
        try:
            d = self["list"].getCurrentDirectory()
        except Exception:
            d = None
        if not d:
            return
        # videos -> series; else audio -> playlist
        try:
            names = [n for n in os.listdir(d) if not n.startswith(".")]
        except Exception:
            return
        has_video = any(os.path.splitext(n)[1].lower() in VIDEO_EXTENSIONS for n in names)
        if has_video:
            from ..player import play_directory
            play_directory(self.session, d)
            return
        tracks = sorted(os.path.join(d, n) for n in names
                        if os.path.splitext(n)[1].lower() in AUDIO_EXTENSIONS)
        if tracks:
            from .audio_player import AudioPlaylistPlayer
            self.session.open(AudioPlaylistPlayer, tracks, 0, None)

    def _settings(self):
        from .wg_setup import WGLocalPlayerSetup
        self.session.open(WGLocalPlayerSetup)

    # --- delete -----------------------------------------------------------
    def _delete(self):
        path = self._selectedPath()
        if not path or not os.path.isfile(path):
            return
        name = os.path.basename(path)
        if path.lower().endswith(".ts"):
            msg = ("Delete this recording?\n\n%s\n\nThis removes the recording and all its "
                   "parts (.meta/.ap/.sc/.cuts/.eit). It cannot be undone." % name)
        else:
            msg = "Delete this file?\n\n%s\n\nThis cannot be undone." % name
        from .themed import MessageBox
        self.session.openWithCallback(
            lambda yes: self._doDelete(path) if yes else None,
            MessageBox, msg, MessageBox.TYPE_YESNO)

    def _doDelete(self, path):
        # a recording is <name>.ts with companions it owns -- remove them too so
        # no orphans are left behind; a plain media file is just itself
        targets = [path]
        if path.lower().endswith(".ts"):
            for suf in (".meta", ".ap", ".sc", ".cuts", ".eit2"):
                targets.append(path + suf)
            targets.append(os.path.splitext(path)[0] + ".eit")
        for t in targets:
            try:
                if os.path.isfile(t):
                    os.remove(t)
            except Exception:
                pass
        # reload the folder so the row disappears
        try:
            self["list"].changeDir(self["list"].getCurrentDirectory())
            self._refreshPath()
        except Exception:
            pass
