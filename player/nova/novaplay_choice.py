# -*- coding: utf-8 -*-
"""NovaPlay's own choice dialog, styled like the rest of the plugin.

Drop-in for Screens.ChoiceBox.ChoiceBox as NovaPlay uses it:
    session.openWithCallback(cb, NovaChoiceBox, "Title", [(label, value), ...])
    session.openWithCallback(cb, NovaChoiceBox, title=..., list=[...])
The callback gets the chosen tuple, or None on EXIT (same as ChoiceBox).

The image's ChoiceBox draws in the receiver skin's colours; this one is a
rounded dark card with a gold title and gold selection, sized to the list.
Keys: ▲ ▼ move, ◀ ▶ page, 1-9 pick directly, OK choose, EXIT back.
"""
from Screens.Screen import Screen
from .novaplay_theme import TH_GOLD, TH_GOLD_INT  # [theme]
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList

from .plugin_gridlist import scale_skin_xml, ft

_W = 1100
GOLD_ = TH_GOLD
_ROW = 56
_MAX_ROWS = 10


class _ChoiceList(object):
    """[2026-10-30] the choice list: each row draws a gold bar at its left
    that shows only on the selected row (like the side panels), and the
    selected text turns gold -- built lazily so tests without Enigma2 work"""

    def __new__(cls, labels, width, row, font=28, nums=None):
        from Components.GUIComponent import GUIComponent
        from Components.MultiContent import MultiContentEntryText
        from enigma import eListbox, eListboxPythonMultiContent, gFont, RT_HALIGN_LEFT, RT_VALIGN_CENTER

        class ChoiceList(GUIComponent):
            GUI_WIDGET = eListbox

            def __init__(self):
                GUIComponent.__init__(self)
                self.l = eListboxPythonMultiContent()
                self.l.setFont(0, gFont("Regular", ft(font)))
                self.l.setItemHeight(row)
                rows = []
                # [2026-11-12] the number key of a row in its own column, before the text
                nx = 56 if nums else 0
                for k, lb in enumerate(labels):
                    row_ = [lb,
                            MultiContentEntryText(pos=(4, 10), size=(6, row - 20), text="",
                                                  backcolor=0x1A121822, backcolor_sel=TH_GOLD_INT)]
                    if nums and nums[k]:
                        row_.append(MultiContentEntryText(pos=(28, 0), size=(nx - 12, row), font=0,
                                                          flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=nums[k],
                                                          color=0x8B949E, color_sel=TH_GOLD_INT))
                    row_.append(MultiContentEntryText(pos=(28 + nx, 0), size=(width - 40 - nx, row), font=0,
                                                      flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=lb,
                                                      color=0xD6DCE5, color_sel=TH_GOLD_INT))
                    rows.append(row_)
                self.l.setList(rows)

            def postWidgetCreate(self, instance):
                instance.setContent(self.l)
                instance.setItemHeight(row)
                try:
                    instance.setSelectionEnable(True)
                except Exception:
                    pass

            def preWidgetDelete(self, instance):
                instance.setContent(None)

            def _mv(self, how):
                if self.instance:
                    self.instance.moveSelection(getattr(self.instance, how))

            def up(self):
                self._mv("moveUp")

            def down(self):
                self._mv("moveDown")

            def pageUp(self):
                self._mv("pageUp")

            def pageDown(self):
                self._mv("pageDown")

            def getSelectedIndex(self):
                return self.l.getCurrentSelectionIndex()

            def moveToIndex(self, i):
                if self.instance:
                    self.instance.moveSelectionTo(i)

        return ChoiceList()


class NovaChoiceBox(Screen):
    # [2026-11-12] the size as class values, so a caller can make a bigger one
    # (WGFileManager's menus: ui/themed.py)
    W, ROW, MAX_ROWS, FONT = _W, _ROW, _MAX_ROWS, 28

    def __init__(self, session, title="", list=None, keys=None, selection=0, **kwargs):
        _W, _ROW, _MAX_ROWS = self.W, self.ROW, self.MAX_ROWS
        items = []
        for it in (list or []):
            if isinstance(it, (tuple, type([]))):
                items.append(tuple(it) if it else ("",))
            else:
                items.append((str(it),))
        self._items = items
        rows = max(1, min(_MAX_ROWS, len(items)))
        lh = rows * _ROW
        h = 104 + lh + 74
        self.skin = scale_skin_xml("""
        <screen name="NovaChoiceBox{rows}_{w}" position="center,center" size="{w},{h}" flags="wfNoBorder" backgroundColor="transparent">
            <eLabel theme="menu" position="0,0" size="{w},{h}" backgroundColor="#1A121822" cornerRadius="18" zPosition="0" />
            <widget name="title" position="36,20" size="{tw},48" font="Bold;32" foregroundColor="#F2C230" transparent="1" zPosition="2" />
            <eLabel position="36,76" size="120,4" backgroundColor="#F2C230" cornerRadius="2" zPosition="2" />
            <widget name="list" position="22,100" size="{lw},{lh}" scrollbarMode="showNever" font="Regular;{fs}" itemHeight="{row}"
                foregroundColor="#D6DCE5" foregroundColorSelected="#F2C230" backgroundColor="#1A121822" backgroundColorSelected="#222B3A" zPosition="2" />
            <widget name="hint" position="36,{hy}" size="{tw},40" font="Regular;22" valign="center" foregroundColor="#A3ADBB" transparent="1" zPosition="2" />
        </screen>""".format(w=_W, h=h, tw=_W - 72, lw=_W - 44, lh=lh, row=_ROW, hy=h - 62, rows=rows, fs=self.FONT))
        Screen.__init__(self, session)
        self.skinName = ["NovaChoiceBox%d_%d" % (rows, _W)]
        # [2026-11-12] a long title (a file name) is cut to the card's width (the
        # "menu" frame has a straight top, so the whole width is free)
        t = str(title or "")
        cut = max(24, int((_W - 72) / 17.5))
        self["title"] = Label(t if len(t) <= cut else t[:cut - 1].rstrip() + u"\u2026")
        # [2026-11-12] 1-9 go to the first nine rows you can pick (a dividing line
        # has no number), and the number stands beside its row
        self._keys = [i for i in range(len(items)) if not self._isLine(i)][:9]
        nums = [u""] * len(items)
        for n, i in enumerate(self._keys):
            nums[i] = str(n + 1)
        try:
            self["list"] = _ChoiceList([str(i[0]) for i in items], _W - 44, _ROW, self.FONT, nums)
        except Exception:
            self["list"] = MenuList([str(i[0]) for i in items])
        more = len(items) > _MAX_ROWS
        self["hint"] = Label(u"OK  Choose    ▲ ▼  Move{}    1–9  The row with that number    EXIT  Back".format(
            u"    ◀ ▶  Page" if more else u""))
        self._start = max(0, min(int(selection or 0), len(items) - 1)) if items else 0
        acts = {
            "ok": self._ok,
            "cancel": lambda: self.close(None),
            "up": lambda: self._step(-1),
            "down": lambda: self._step(1),
            "left": lambda: self._page(-1),
            "right": lambda: self._page(1),
        }
        for n in range(1, 10):
            acts[str(n)] = (lambda k=n: self._pickNumber(k))
        self["actions"] = ActionMap(["OkCancelActions", "DirectionActions", "NumberActions"], acts, -1)
        self.onLayoutFinish.append(self._init)

    def _init(self):
        try:
            start = self._start
            while start < len(self._items) - 1 and self._isLine(start):
                start += 1
            if start:
                self["list"].moveToIndex(start)
        except Exception:
            pass

    # [2026-11-12] a dividing line (a row of "─" with no value) is skipped by
    # ▲ ▼ and can't be picked, so the cursor never stops on it
    def _isLine(self, i):
        try:
            it = self._items[i]
            return (len(it) < 2 or it[1] is None) and bool(it[0]) and set(str(it[0]).strip()) <= set(u"\u2500\u2014-=\u2550 ")
        except Exception:
            return False

    def _cur(self):
        try:
            return int(self["list"].getSelectedIndex() or 0)
        except Exception:
            return 0

    def _step(self, d):
        n = len(self._items)
        if not n:
            return
        i = self._cur()
        for _k in range(n):
            i = (i + d) % n
            if not self._isLine(i):
                break
        try:
            self["list"].moveToIndex(i)
        except Exception:
            (self["list"].up if d < 0 else self["list"].down)()

    def _page(self, d):
        (self["list"].pageUp if d < 0 else self["list"].pageDown)()
        i = self._cur()
        if self._isLine(i):
            self._step(d)

    def _pickNumber(self, k):
        if 0 < k <= len(self._keys):
            self._pick(self._keys[k - 1])

    def _pick(self, i):
        if 0 <= i < len(self._items) and not self._isLine(i):
            self.close(self._items[i])

    def _ok(self):
        try:
            i = self["list"].getSelectedIndex()
        except Exception:
            i = -1
        self._pick(i)


class NovaMessageBox(Screen):
    """Drop-in for Screens.MessageBox.MessageBox as NovaPlay uses it:
        session.open(NovaMessageBox, text, NovaMessageBox.TYPE_INFO, timeout=5)
        session.openWithCallback(cb, NovaMessageBox, text, NovaMessageBox.TYPE_YESNO, default=False)
    YES/NO closes with True/False (EXIT = False, timeout = the default);
    the other types close with True. Rounded card, gold title (red for
    errors), Yes / No buttons, countdown when there is a timeout."""
    TYPE_YESNO = 0
    TYPE_INFO = 1
    TYPE_WARNING = 2
    TYPE_ERROR = 3
    _TITLES = {0: u"Please confirm", 1: u"Information", 2: u"Warning", 3: u"Error"}
    # [2026-11-12] the size as class values, so a caller can make a bigger one
    # (WGFileManager's messages: ui/themed.py). CPL: characters per line;
    # FONTS: (font, line height) for short / longer / long text
    W, CPL, FONTS, TITLE, BTN = _W, 62, ((28, 40), (24, 33), (22, 29)), 30, (240, 60, 28)

    def __init__(self, session, text="", type=1, timeout=-1, default=True, title=None, **kwargs):
        from enigma import eTimer
        _W = self.W
        self._type = type
        self._yes = bool(default) if type == self.TYPE_YESNO else True
        text = str(text or "")
        lines = 0
        for para in text.split("\n"):
            lines += max(1, -(-len(para) // self.CPL))
        if lines <= 10:
            font, lh = self.FONTS[0]
        elif lines <= 16:
            font, lh = self.FONTS[1]
        else:
            font, lh = self.FONTS[2]
        lines = min(lines, 24)
        th = max(lh, lines * lh)
        bw, bht, bf = self.BTN
        bh = bht + 16 if type == self.TYPE_YESNO else 0
        h = 104 + th + 24 + bh + 60
        accent = "#E5484D" if type == self.TYPE_ERROR else GOLD_
        parts = ["""
        <screen name="NovaMessageBox{t}_{th}_{f}_{w}" position="center,center" size="{w},{h}" flags="wfNoBorder" backgroundColor="transparent">
            <eLabel theme="menu" position="0,0" size="{w},{h}" backgroundColor="#1A121822" cornerRadius="18" zPosition="0" />
            <widget name="title" position="36,20" size="{tw},48" font="Bold;{tf}" foregroundColor="{a}" transparent="1" zPosition="2" />
            <eLabel position="36,74" size="120,4" backgroundColor="{a}" cornerRadius="2" zPosition="2" />
            <widget name="text" position="36,104" size="{tw},{th}" font="Regular;{f}" foregroundColor="#E6EAF0" transparent="1" zPosition="2" />
            <widget name="hint" position="36,{hy}" size="{tw},40" font="Regular;22" valign="center" foregroundColor="#A3ADBB" transparent="1" zPosition="2" />
        """.format(t=type, th=th, f=font, w=_W, h=h, tw=_W - 72, a=accent, hy=h - 58, tf=self.TITLE)]
        if bh:
            by = 104 + th + 24
            parts.append("""
            <widget name="bYes" position="36,{by}" size="{bw},{bh}" font="Bold;{bf}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#2B3648" cornerRadius="12" zPosition="2" />
            <widget name="bNo" position="{nx},{by}" size="{bw},{bh}" font="Bold;{bf}" halign="center" valign="center" foregroundColor="#FFFFFF" backgroundColor="#2B3648" cornerRadius="12" zPosition="2" />
            """.format(by=by, bw=bw, bh=bht, bf=bf, nx=36 + bw + 20))
        parts.append("</screen>")
        self.skin = scale_skin_xml("".join(parts))
        Screen.__init__(self, session)
        self.skinName = ["NovaMessageBox%d_%d_%d_%d" % (type, th, font, _W)]
        self["title"] = Label(title or self._TITLES.get(type, u""))
        self["text"] = Label(text)
        self["hint"] = Label("")
        if bh:
            self["bYes"] = Label(u"Yes")
            self["bNo"] = Label(u"No")
        self._left = int(timeout) if timeout and int(timeout) > 0 else 0
        self._timer = eTimer()
        self._timer.callback.append(self._tick)
        acts = {
            "ok": self._ok,
            "cancel": lambda: self.close(False if self._type == self.TYPE_YESNO else True),
            "left": lambda: self._flip(),
            "right": lambda: self._flip(),
            "up": lambda: self._flip(),
            "down": lambda: self._flip(),
        }
        self["actions"] = ActionMap(["OkCancelActions", "DirectionActions"], acts, -1)
        self.onLayoutFinish.append(self._start)
        self.onClose.append(self._timer.stop)

    def _start(self):
        self._paint()
        if self._left:
            self._timer.start(1000, False)

    def _paint(self):
        if self._type == self.TYPE_YESNO:
            try:
                from skin import parseColor
                for name, on in (("bYes", self._yes), ("bNo", not self._yes)):
                    inst = self[name].instance
                    if inst is not None:
                        inst.setBackgroundColor(parseColor(GOLD_ if on else "#2B3648"))
                        inst.setForegroundColor(parseColor("#0C1017" if on else "#FFFFFF"))
                        inst.invalidate()
            except Exception:
                pass
            hint = u"◀ ▶  Choose    OK  Confirm    EXIT  No"
        else:
            hint = u"OK  Close"
        if self._left:
            hint += u"      ({}s)".format(self._left)
        self["hint"].setText(hint)

    def _flip(self):
        if self._type == self.TYPE_YESNO:
            self._yes = not self._yes
            self._left = 0          # the user is deciding: stop the countdown
            self._timer.stop()
            self._paint()

    def _tick(self):
        self._left -= 1
        if self._left <= 0:
            self._timer.stop()
            self._ok()
            return
        self._paint()

    def _ok(self):
        self.close(self._yes if self._type == self.TYPE_YESNO else True)
