# -*- coding: utf-8 -*-
"""WGFileManager -- the Nova player for local files.

A thin subclass of NovaPlay's player (plugin_screen_player.py), so the copied
NovaPlay files stay as close to NovaPlay's own as possible and are easy to
update. Only what makes no sense for a file on disk changes:

  * RED   "Next server"     -> "Previous": the previous video in the folder
  * MENU  Timer tab          -> no "Record stream" row (the file is already here)
"""
from enigma import eTimer
from .plugin_screen_player import NovaPlaySimplePlayer
from .plugin_common import my_log


from .plugin_player_panel import NovaMenuPanel, _sp_skin
from .plugin_gridlist import scale_skin_xml


class NovaLocalMenuPanel(NovaMenuPanel):
    """[2026-11-12] MENU for a file on disk: the tab is "Timer" (Sleep and
    Chapters); there is nothing to record or download"""
    TABS = tuple((k, (u"Timer" if k == "timer" else t), (120 if k == "timer" else w))
                 for k, t, w in NovaMenuPanel.TABS)
    skin = scale_skin_xml(_sp_skin("NovaLocalMenuPanel", TABS))


class NovaLocalPlayer(NovaPlaySimplePlayer):
    _MENU_PANEL = NovaLocalMenuPanel
    # [2026-11-12] for Help (MENU > Player): what differs for a file on disk
    _HELP_RED = u"previous video in the folder"
    _HELP_MENU = u"picture, enhance, sleep timer / chapters, player (engine, help)"
    _HELP_EPG = False

    def __init__(self, session, title, candidates, previous_service=None, prev_episode=None, **kw):
        NovaPlaySimplePlayer.__init__(self, session, title, candidates, previous_service, **kw)
        self._prev_episode = prev_episode
        try:
            self["keyRed"].setText(u"Previous" if prev_episode else u"")
            if not prev_episode:
                self["keyDotR"].hide()
        except Exception:
            pass

    def _pl_showOSD(self, auto_hide=True):
        NovaPlaySimplePlayer._pl_showOSD(self, auto_hide)
        if not getattr(self, "_prev_episode", None):      # [2026-11-11] the first file: no red dot without a label
            try:
                self["keyDotR"].hide()
            except Exception:
                pass

    # ── "Resume from …?" No: really from the beginning ───────────────────
    # [2026-11-12] answering No passed 0 to the player and nothing here jumped,
    # yet the film came up at the saved point: the playback engine itself
    # started it there (the log: tracker base 0s, no "Resume seekTo"). So once
    # the film plays, ask the engine where it really is; past 30 s on a start
    # that should be from 0:00, put it back to the beginning.
    def _pl_onConfirmed(self):
        NovaPlaySimplePlayer._pl_onConfirmed(self)
        if int(getattr(self, "_resume_pos", 0) or 0) > 30:
            return
        try:
            # [2026-11-12] every 0.2 s from the start (was once after 1.5 s, so the
            # saved point showed for a moment): back to 0:00 as soon as the engine
            # tells where it is
            self._zero_tries = 0
            self._zero_timer = eTimer()
            self._zero_timer.callback.append(self._pl_checkStartAtZero)
            self._zero_timer.start(200, False)
        except Exception as e:
            my_log("start check failed (non-fatal): {}".format(e))

    _ZERO_WATCH = 40          # x 0.2 s: watch the first 8 s

    def _pl_checkStartAtZero(self):
        """[2026-11-12] the engine may start at 0:00 and jump to its saved point a
        moment later, so the first 8 s are watched (not only the first answer):
        every time it is past 30 s it goes back to 0:00. A jump of your own (◀ ▶,
        0-9) ends the watch."""
        self._zero_tries = getattr(self, "_zero_tries", 0) + 1
        done = self._zero_tries >= self._ZERO_WATCH
        try:
            if int(getattr(self, "_resume_pos", 0) or 0) > 30:
                done = True                             # a resume was chosen meanwhile
                return
            from . import novaplay_tracker
            if int(getattr(novaplay_tracker, "_GLOBAL_LAST_SEEK_TARGET", -1) or -1) > 0:
                done = True                             # you jumped yourself
                return
            svc = self.session.nav.getCurrentService()
            sk = svc and svc.seek()
            r = sk.getPlayPosition() if sk else None
            if not r or r[0] != 0:
                return
            secs = int(r[1] // 90000)
            if secs > 30:
                sk.seekTo(0)
                import time
                with novaplay_tracker._GLOBAL_POS_LOCK:
                    novaplay_tracker._GLOBAL_LAST_SEEK_TARGET = 0
                    novaplay_tracker._GLOBAL_PLAY_START_POS = 0
                    novaplay_tracker._GLOBAL_PLAY_START_WALL = time.time()
                my_log("start check: the engine went to {}s by itself after {:.1f}s -- back to 0:00".format(
                    secs, self._zero_tries * 0.2))
            elif done:
                my_log("start check: at {}s after 8 s, started from the beginning".format(secs))
        except Exception as e:
            my_log("start check error: {}".format(e))
            done = True
        finally:
            if done:
                try:
                    self._zero_timer.stop()
                except Exception:
                    pass

    # [2026-11-12] "Resume from …?" Yes: ExtePlayer3 itself already starts the film
    # at the saved point, and the player's own jump ~6 s later went back to that
    # point again, so the first seconds played twice. Before jumping, ask the
    # engine where it is: already there (up to 20 s past it) -> no jump.
    def _pl_doSeek(self):
        target = int(getattr(self, "_resume_pos", 0) or 0)
        if target > 30 and not getattr(self, "_seek_retry_count", 0):
            try:
                svc = self.session.nav.getCurrentService()
                sk = svc and svc.seek()
                r = sk.getPlayPosition() if sk else None
                if r and r[0] == 0:
                    secs = int(r[1] // 90000)
                    if target - 5 <= secs <= target + 20:
                        my_log("Resume: the engine is already at {}s (target {}s) -- no jump".format(secs, target))
                        from . import novaplay_tracker
                        import time
                        with novaplay_tracker._GLOBAL_POS_LOCK:
                            novaplay_tracker._GLOBAL_PLAY_START_POS = secs
                            novaplay_tracker._GLOBAL_PLAY_START_WALL = time.time()
                            novaplay_tracker._GLOBAL_SAVE_FLOOR = max(0, target - 5)
                        return
                    my_log("Resume: the engine is at {}s, jumping to {}s".format(secs, target))
            except Exception as e:
                my_log("Resume position check failed (non-fatal): {}".format(e))
        NovaPlaySimplePlayer._pl_doSeek(self)

    # ── RED: previous file in the folder ─────────────────────────────────
    def _pl_nextServer(self):
        if getattr(self, "_studioOverlayActive", False) or getattr(self, "_autonext_active", False):
            return
        prev = getattr(self, "_prev_episode", None)
        if not prev or not self._on_next:
            self["status"].setText(u"This is the first file")
            self._pl_showOSD(True)
            return
        my_log("nova: previous file {}".format(prev.get("url", "")))
        self._pl_nextAnswer(True, prev)

    # ── MENU › Timer: Sleep, Chapters (no recording for a local file) ────
    def _menuTimerItems(self):
        rows = NovaPlaySimplePlayer._menuTimerItems(self)
        return [rows[0], rows[2]] if len(rows) >= 3 else rows

    def _onMenuPanel(self, res):
        if res and res[0] == "timer" and res[1] == 1:
            res = ("timer", 2)                      # row 1 here is Chapters
        return NovaPlaySimplePlayer._onMenuPanel(self, res)
