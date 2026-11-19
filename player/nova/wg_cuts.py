# -*- coding: utf-8 -*-
"""WG Local Player -- cut marks and bookmarks for recordings.

Marks are stored through the service's own cue sheet (iCueSheet), which is what
Enigma2 persists to <name>.ts.cuts, so the marks this editor makes are the same
ones the native movie player reads. Each mark is (pts, type) with pts in 90 kHz:
  0 IN · 1 OUT · 2 bookmark · 3 last-played.
This module manages marks and jumps between them; it does not auto-skip during
playback (the IN/OUT keep-vs-cut behaviour is left to a later, box-verified step).
"""
CUT_IN, CUT_OUT, CUT_MARK, CUT_LAST = 0, 1, 2, 3
_PTS = 90000
_NEAR = 3 * _PTS                 # "near" tolerance for toggling a bookmark


def _cue(session):
    try:
        svc = session.nav.getCurrentService()
        return svc.cueSheet() if svc else None
    except Exception:
        return None


def get_marks(session):
    c = _cue(session)
    if not c:
        return []
    try:
        return sorted((tuple(m) for m in (c.getCutList() or [])), key=lambda m: m[0])
    except Exception:
        return []


def set_marks(session, marks):
    c = _cue(session)
    if not c:
        return False
    try:
        c.setCutList(sorted((tuple(m) for m in marks), key=lambda m: m[0]))
        return True
    except Exception:
        return False


def current_pts(session):
    """play position in 90 kHz, or -1 if it can't be read (a stream / no seek)."""
    try:
        svc = session.nav.getCurrentService()
        sk = svc.seek() if svc else None
        r = sk.getPlayPosition() if sk else None
        if r and not r[0] and r[1] > 0:
            return int(r[1])
    except Exception:
        pass
    return -1


def seek_to(session, pts):
    try:
        svc = session.nav.getCurrentService()
        sk = svc.seek() if svc else None
        if sk:
            sk.seekTo(int(pts))
            return True
    except Exception:
        pass
    return False


def toggle_bookmark(session, pts):
    """Remove a bookmark near pts if there is one, else add one.
    Returns True when a bookmark was added, False when one was removed/none."""
    marks = get_marks(session)
    kept = [m for m in marks
            if not (m[1] == CUT_MARK and abs(m[0] - pts) <= _NEAR)]
    if len(kept) != len(marks):
        set_marks(session, kept)
        return False
    marks.append((int(pts), CUT_MARK))
    set_marks(session, marks)
    return True


def add_mark(session, pts, typ):
    marks = get_marks(session)
    marks.append((int(pts), int(typ)))
    set_marks(session, marks)


def clear_marks(session, keep_last=True):
    """Drop IN/OUT/bookmarks; keep the last-played mark so resume still works."""
    marks = [m for m in get_marks(session) if keep_last and m[1] == CUT_LAST]
    set_marks(session, marks)


def next_mark(session, pts):
    for m in get_marks(session):
        if m[1] in (CUT_IN, CUT_OUT, CUT_MARK) and m[0] > pts + _PTS:
            return m[0]
    return -1


def prev_mark(session, pts):
    cand = [m[0] for m in get_marks(session)
            if m[1] in (CUT_IN, CUT_OUT, CUT_MARK) and m[0] < pts - _PTS]
    return max(cand) if cand else -1
