# -*- coding: utf-8 -*-
"""WG Local Player -- Enigma2 recording metadata (Phase 2).

A recording made by the box is <name>.ts with sidecar files:
  <name>.ts.meta  -- line 0 the service ref, line 1 the EPG event name (title),
                     line 2 short description, line 3 extended description, ...
  <name>.ts.cuts  -- cut marks, 12 bytes each: 8-byte PTS (90 kHz) + 4-byte type;
                     type 3 is the "last played" position (the box's resume point)

recording_title(path)   the EPG title for a .ts (so the player shows "The Eye",
                        not "20261116 0720 - Mix - THE EYE"); None if not a
                        recording / no title
recording_resume(path)  the box's own resume position in seconds (0 if none)
"""
import os
import struct

_CUT_TYPE_LAST = 3


def recording_title(path):
    if not path or not path.lower().endswith(".ts"):
        return None
    meta = path + ".meta"
    try:
        with open(meta, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except Exception:
        return None
    # line 1 is the event name; fall back to nothing if it is blank
    title = lines[1].strip() if len(lines) > 1 else ""
    return title or None


def recording_resume(path):
    """seconds into the recording the box last stopped at, else 0"""
    if not path:
        return 0
    cuts = path + ".cuts"
    try:
        with open(cuts, "rb") as f:
            data = f.read()
    except Exception:
        return 0
    last = 0
    for i in range(0, len(data) - 11, 12):
        try:
            pts, typ = struct.unpack(">QI", data[i:i + 12])
        except Exception:
            break
        if typ == _CUT_TYPE_LAST:
            last = int(pts // 90000)
    return last if last > 0 else 0
