# -*- coding: utf-8 -*-
"""WG Local Player -- a simple sleep timer.

A single module-level eTimer that puts the box into standby after a chosen
number of minutes. The Enigma2 session lives for the whole GUI, so holding a
reference to it is safe. 0 minutes cancels a running timer."""
import time

_state = {"timer": None, "session": None, "fire_at": 0}


def _fire():
    _state["fire_at"] = 0
    try:
        from Screens.Standby import Standby, inStandby
        sess = _state.get("session")
        if sess is not None and inStandby is None:
            sess.open(Standby)
    except Exception:
        pass


def set_sleep(session, minutes):
    """Start (or restart) the sleep timer. minutes <= 0 cancels it."""
    cancel()
    try:
        minutes = int(minutes)
    except Exception:
        return False
    if minutes <= 0:
        return False
    try:
        from enigma import eTimer
        t = eTimer()
        try:
            t.callback.append(_fire)
        except Exception:
            t.timeout.get().append(_fire)      # older API
        t.start(minutes * 60 * 1000, True)     # single shot
        _state.update(timer=t, session=session, fire_at=time.time() + minutes * 60)
        return True
    except Exception:
        return False


def cancel():
    t = _state.get("timer")
    if t is not None:
        try:
            t.stop()
        except Exception:
            pass
    _state.update(timer=None, fire_at=0)


def remaining_minutes():
    """Minutes left on a running timer, or 0 if none."""
    fa = _state.get("fire_at") or 0
    if fa <= 0:
        return 0
    left = fa - time.time()
    return int(left // 60) + 1 if left > 0 else 0
