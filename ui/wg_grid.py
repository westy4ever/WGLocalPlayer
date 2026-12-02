# -*- coding: utf-8 -*-
"""WG Local Player -- a poster view of the current folder.

A visual library: each media file in the folder shows its artwork (a poster
sitting next to the video, else a TMDb poster fetched in the background by the
image cache) with its title and watched mark. Built on the same single-column
eListboxPythonMultiContent the rest of the plugin already uses, so it renders
the same way everywhere. OK plays; EXIT returns to the list browser.
"""
import os

from Screens.Screen import Screen
from Components.GUIComponent import GUIComponent
from Components.ActionMap import ActionMap
from Components.Label import Label
from enigma import (eListbox, eListboxPythonMultiContent, gFont, eTimer,
                    RT_HALIGN_LEFT, RT_VALIGN_CENTER)
from Components.MultiContent import (MultiContentEntryText,
                                     MultiContentEntryPixmapAlphaBlend)

from ..player.nova.plugin_gridlist import ft, sc, scale_skin_xml, grow_skin_xml
from ..player.nova.novaplay_cardlist import _pixmap

TEXT, MUTED, GOLD = 0xF0F6FC, 0xA3ADBB, 0xF2C230
P_W, P_H = 121, 182                       # poster thumb (2:3), pre-scale (grown ~1.3x for the large window)


def _poster_file(path):
    """A ready-to-draw image file for this media path, or "" if not cached yet
    (a background TMDb fetch is kicked off so a later repaint picks it up)."""
    try:
        from ..player.nova import _find_poster
        from ..player.nova.plugin_imagecache import (getCachedImage,
                                                     requestImageAsyncPriority)
        addr = _find_poster(path)
        if not addr:
            return ""
        got = getCachedImage(addr)
        if got:
            return got
        if addr.startswith("tmdb:"):
            requestImageAsyncPriority(addr)          # fetch; repaint will catch it
        return ""
    except Exception:
        return ""


class PosterList(GUIComponent):
    GUI_WIDGET = eListbox

    def __init__(self, width=1500):
        GUIComponent.__init__(self)
        self.width = int(width)
        self.row_h = sc(P_H + 28)
        self.l = eListboxPythonMultiContent()
        self.l.setFont(0, gFont("Regular", ft(39)))
        self.l.setFont(1, gFont("Regular", ft(29)))
        self.l.setItemHeight(self.row_h)
        self._rows = []

    def postWidgetCreate(self, instance):
        instance.setContent(self.l)

    def preWidgetRemove(self, instance):
        instance.setContent(None)

    def setRows(self, rows):
        self._rows = list(rows or [])
        self.l.setList(self._rows)

    def getSelectedIndex(self):
        try:
            return max(0, self.l.getCurrentSelectionIndex())
        except Exception:
            return 0

    def moveToIndex(self, idx):
        if self.instance is not None:
            try:
                self.instance.moveSelectionTo(int(idx))
            except Exception:
                pass

    def up(self):
        if self.instance:
            self.instance.moveSelection(self.instance.moveUp)

    def down(self):
        if self.instance:
            self.instance.moveSelection(self.instance.moveDown)


class WGLocalPlayerPoster(Screen):
    skin = None

    def __init__(self, session, directory, files):
        self.skin = scale_skin_xml(grow_skin_xml("""
        <screen name="WGLocalPlayerPoster" position="center,center" size="1200,760" title="WG Local Player — Poster view">
            <widget name="path" position="30,18" size="1140,38" font="Regular;26" foregroundColor="#9BB4D0" transparent="1" />
            <widget name="list" position="30,70" size="1140,606" scrollbarMode="showOnDemand" />
            <eLabel position="30,688" size="1140,2" backgroundColor="#243244" />
            <widget name="hint" position="30,700" size="1140,44" font="Regular;20" foregroundColor="#7E93AD" transparent="1" />
        </screen>
        """, 1760, 1000, uniform=True))
        Screen.__init__(self, session)
        self.setTitle("WG Local Player — Poster view")
        self._dir = directory
        self._files = list(files or [])
        self["list"] = PosterList(1500)
        self["path"] = Label(directory)
        self["hint"] = Label("OK play   ·   ▲▼ move   ·   EXIT list view")
        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions"],
            {"ok": self._ok, "cancel": self.close,
             "up": self["list"].up, "down": self["list"].down}, -1)
        self._repaints = 0
        self._timer = eTimer()
        try:
            self._timer.callback.append(self._tick)
        except Exception:
            self._timer.timeout.get().append(self._tick)
        self.onLayoutFinish.append(self._first)

    def _first(self):
        self._rebuild()
        self._timer.start(900, False)            # poll until posters arrive

    def _label(self, path):
        from .wg_browser import _clean_label
        return _clean_label(path)

    def _tag(self, path):
        from .wg_browser import _watch_tag
        return _watch_tag(path)

    def _row(self, path):
        pw, ph = sc(P_W), sc(P_H)
        img = _poster_file(path)
        entry = [path]
        pm = _pixmap(img) if img else None
        if pm is not None:
            entry.append(MultiContentEntryPixmapAlphaBlend(
                pos=(sc(4), sc(8)), size=(pw, ph), png=pm))
        else:
            # a simple placeholder block so the layout stays steady
            entry.append(MultiContentEntryText(
                pos=(sc(4), sc(8)), size=(pw, ph), font=1,
                flags=RT_VALIGN_CENTER, text="", backcolor=0x1A2230))
        tx = sc(P_W) + sc(32)
        entry.append(MultiContentEntryText(
            pos=(tx, sc(26)), size=(self["list"].width - tx - sc(26), sc(58)),
            font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
            text=self._label(path), color=TEXT))
        tag = self._tag(path)
        if tag:
            entry.append(MultiContentEntryText(
                pos=(tx, sc(95)), size=(sc(395), sc(45)),
                font=1, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text=tag, color=GOLD))
        return entry

    def _rebuild(self):
        idx = self["list"].getSelectedIndex()
        self["list"].setRows([self._row(p) for p in self._files])
        self["list"].moveToIndex(idx)

    def _tick(self):
        self._repaints += 1
        self._rebuild()                          # cached posters show up
        if self._repaints >= 12:                 # ~11s, then stop polling
            try:
                self._timer.stop()
            except Exception:
                pass

    def _ok(self):
        i = self["list"].getSelectedIndex()
        if 0 <= i < len(self._files):
            from ..wg_play import play_media
            play_media(self.session, self._files[i])
