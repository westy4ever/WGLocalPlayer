# -*- coding: utf-8 -*-
"""WG Local Player -- the playback queue (playlist) screen.

Shows the files gathered with YELLOW across folders (the browser's queue).
Play them all, remove one, reorder, or clear. Returns (action, order) to the
browser, where action is "play" or "back" and order is the edited queue.
"""
import os

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList


def _label(path):
    # reuse the browser's clean label (EPG title for recordings, tidy names)
    try:
        from .wg_browser import _clean_label
        return _clean_label(path)
    except Exception:
        return os.path.basename(path)


class WGQueueScreen(Screen):
    skin = None

    def __init__(self, session, order):
        from ..player.nova.plugin_gridlist import scale_skin_xml, grow_skin_xml
        self.skin = scale_skin_xml(grow_skin_xml("""
        <screen name="WGLocalPlayerQueue" position="center,center" size="1100,720" title="Playlist">
            <widget name="title" position="30,18" size="820,40" font="Regular;28" foregroundColor="#F2C230" transparent="1" />
            <widget name="count" position="850,18" size="220,40" font="Regular;26" halign="right" foregroundColor="#9BB4D0" transparent="1" />
            <widget name="list" position="30,74" size="1040,560" scrollbarMode="showOnDemand" itemHeight="46" font="Regular;30" />
            <eLabel position="30,646" size="1040,2" backgroundColor="#243244" />
            <widget name="hint" position="30,658" size="1040,44" font="Regular;20" foregroundColor="#7E93AD" transparent="1" />
        </screen>
        """, 1760, 1000))
        Screen.__init__(self, session)
        self.setTitle("Playlist")
        self._order = [p for p in (order or []) if p]
        self["title"] = Label("Playlist")
        self["count"] = Label("")
        self["list"] = MenuList([])
        self["hint"] = Label(
            u"OK / GREEN play all   ·   YELLOW remove   ·   ◀ ▶ move up/down   ·   RED clear   ·   EXIT back")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self._play, "green": self._play, "cancel": self._back,
                "red": self._clear, "yellow": self._remove,
                "up": self._up, "down": self._down,
                "left": self._moveUp, "right": self._moveDown,
            }, -1)
        self.onLayoutFinish.append(self._refresh)

    def _idx(self):
        i = self["list"].getSelectionIndex()
        return i if (i is not None and 0 <= i < len(self._order)) else -1

    def _refresh(self, index=None):
        self["list"].setList([u"%2d.  %s" % (i + 1, _label(p))
                              for i, p in enumerate(self._order)])
        if self._order:
            if index is None:
                index = self["list"].getSelectionIndex() or 0
            self["list"].moveToIndex(max(0, min(index, len(self._order) - 1)))
        n = len(self._order)
        self["count"].setText("%d track%s" % (n, "" if n == 1 else "s"))

    # --- navigation -------------------------------------------------------
    def _up(self):
        self["list"].up()

    def _down(self):
        self["list"].down()

    # --- edit -------------------------------------------------------------
    def _remove(self):
        i = self._idx()
        if i < 0:
            return
        del self._order[i]
        self._refresh(i)

    def _moveUp(self):
        i = self._idx()
        if i <= 0:
            return
        self._order[i - 1], self._order[i] = self._order[i], self._order[i - 1]
        self._refresh(i - 1)

    def _moveDown(self):
        i = self._idx()
        if i < 0 or i >= len(self._order) - 1:
            return
        self._order[i + 1], self._order[i] = self._order[i], self._order[i + 1]
        self._refresh(i + 1)

    def _clear(self):
        if not self._order:
            return
        from .themed import MessageBox
        self.session.openWithCallback(
            lambda yes: self._doClear() if yes else None,
            MessageBox, "Clear the whole playlist (%d)?" % len(self._order),
            MessageBox.TYPE_YESNO)

    def _doClear(self):
        self._order = []
        self._refresh(0)

    # --- leave ------------------------------------------------------------
    def _play(self):
        self.close(("play", list(self._order)))

    def _back(self):
        self.close(("back", list(self._order)))
