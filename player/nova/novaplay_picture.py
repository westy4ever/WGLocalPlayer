# -*- coding: utf-8 -*-
"""
Picture modes for the NovaPlay player (Menu panel -> Picture column).

Uses the box's own video controls under /proc/stb (Enigma2 drivers):
  * /proc/stb/video/policy   - how 4:3 pictures are shown on a 16:9 TV
    /proc/stb/video/policy2  - how 16:9 pictures are shown (and, on most
    drivers, other aspect mismatches): letterbox / panscan / bestfit /
    nonlinear (stretch) / scale ... -- only values listed in the matching
    *_choices file are offered.
  * /proc/stb/vmpeg/0/dst_{left,top,width,height} (hex, 720x576 units) -
    the video window. A window larger than the screen is a zoom (crops the
    black bars of 2.35:1 films). Drivers that refuse a window outside the
    screen just keep the normal picture; the player reports it.

Everything changed is remembered and put back when playback ends.
"""
import os

_VIDEO = "/proc/stb/video/"
_VMPEG = "/proc/stb/vmpeg/0/"

# (label, kind, value)
MODES = (
    (u"Letterbox", "policy", "letterbox"),
    (u"Pan & Scan", "policy", "panscan"),
    (u"Best fit", "policy", "bestfit"),
    (u"Stretch", "policy", ("nonlinear", "scale", "full")),
    (u"Zoom 1.15×", "zoom", 1.15),
    (u"Zoom 1.33× — fill 2.35:1", "zoom", 1.33),
)

_saved = {}


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return None


def _write(path, value):
    try:
        if path not in _saved:
            old = _read(path)
            if old is not None:
                _saved[path] = old
        with open(path, "w") as f:
            f.write(str(value))
        return True
    except Exception:
        return False


def _choices(name):
    return (_read(_VIDEO + name + "_choices") or "").split()


def _policy_value(value):
    vals = value if isinstance(value, tuple) else (value,)
    have = set(_choices("policy")) | set(_choices("policy2"))
    for v in vals:
        if v in have:
            return v
    # [2026-11-11] some boxes (Vu+ DUO4K, OpenATV 8) have policy2 but no
    # policy2_choices: offer the mode, apply() writes it and reads it back
    if not have and os.path.exists(_VIDEO + "policy2"):
        return vals[0]
    return None


def available():
    """Modes this box supports -> list of (label, kind, value)."""
    out = []
    for label, kind, value in MODES:
        if kind == "policy":
            v = _policy_value(value)
            if v:
                out.append((label, kind, v))
        elif kind == "zoom" and os.path.exists(_VMPEG + "dst_width"):
            out.append((label, kind, value))
    return out


def _apply_dst():
    _write(_VMPEG + "dst_apply", "1") if os.path.exists(_VMPEG + "dst_apply") else None


def apply(kind, value):
    """-> True when the box accepted the change."""
    restore(keep_pep=True)
    if kind == "policy":
        ok = False
        for name in ("policy", "policy2"):
            ch = _choices(name)
            if value in ch:
                ok = _write(_VIDEO + name, value) or ok
            elif not ch and os.path.exists(_VIDEO + name):
                # no *_choices file: write it, and believe only what reads back
                if _write(_VIDEO + name, value) and _read(_VIDEO + name) == value:
                    ok = True
        return ok
    if kind == "zoom":
        w, h = int(720 * value), int(576 * value)
        left, top = (720 - w) // 2, (576 - h) // 2
        ok = True
        for name, v in (("dst_left", left), ("dst_top", top), ("dst_width", w), ("dst_height", h)):
            ok = _write(_VMPEG + name, "%08x" % (v & 0xFFFFFFFF)) and ok
        _apply_dst()
        if ok:
            got = _read(_VMPEG + "dst_width")
            try:
                ok = int(got, 16) == w
            except Exception:
                ok = False
        return ok
    return False


def clear_zoom():
    """[2026-11-20] Explicitly remove a zoom: write the full-frame (identity)
    window and apply it. Call this ONLY while a film is playing (the Picture
    menu) -- never from restore()/exit, where forcing the plane during the
    shutdown/zap froze the returning TV. Writes directly (not via _write) and
    drops any saved dst originals, so the exit-restore leaves the plane alone."""
    try:
        if not os.path.exists(_VMPEG + "dst_width"):
            return
        for name, v in (("dst_left", 0), ("dst_top", 0), ("dst_width", 720), ("dst_height", 576)):
            try:
                with open(_VMPEG + name, "w") as f:
                    f.write("%08x" % v)
            except Exception:
                pass
        _apply_dst()
        for p in list(_saved):
            if p.startswith(_VMPEG) and "dst_" in p:
                _saved.pop(p, None)
    except Exception:
        pass


def restore(keep_pep=False):
    """Put back everything this module changed (keep_pep: leave brightness /
    contrast / colour as they are)."""
    if not _saved:
        return
    if keep_pep:
        keep = dict((p, v) for p, v in _saved.items() if "pep_" in p or p.endswith("/smooth"))
        for p in keep:
            _saved.pop(p)
        _restore_items()
        _saved.update(keep)
        return
    _restore_items(all_items=True)


def _restore_items(all_items=False):
    if not _saved:
        return
    dst = False
    paths = list(_saved)
    for path, old in list(_saved.items()):
        try:
            with open(path, "w") as f:
                f.write(old)
        except Exception:
            pass
        dst = dst or path.startswith(_VMPEG)
    _saved.clear()
    _pep_level.clear()
    if any("pep_" in p for p in paths):
        try:
            if os.path.exists(_VMPEG + "pep_apply"):
                with open(_VMPEG + "pep_apply", "w") as f:
                    f.write("1")
        except Exception:
            pass
    if dst:
        try:
            if os.path.exists(_VMPEG + "dst_apply"):
                with open(_VMPEG + "dst_apply", "w") as f:
                    f.write("1")
        except Exception:
            pass


# ─── Brightness / contrast / colour (Picture Enhancement, /proc/stb/vmpeg/0/pep_*) ──
# Same files and scale as Enigma2's own Video Enhancement settings:
# level 0..256 (128 = normal), written as "%08X" % (level * 256), then pep_apply.
PEP = (("brightness", u"Brightness"), ("contrast", u"Contrast"), ("saturation", u"Colour"),
       ("hue", u"Hue"), ("sharpness", u"Sharpness"))      # [2026-10-31] + hue, sharpness
PEP_STEP = 16
# normal level of each (OpenATV VideoEnhancement: sharpness 0, the rest 128)
PEP_DEFAULT = {"sharpness": 0}
_pep_level = {}


def pep_default(key):
    return PEP_DEFAULT.get(key, 128)


def pep_available():
    return [(k, lbl) for k, lbl in PEP if os.path.exists(_VMPEG + "pep_" + k)]


def pep_get(key):
    if key in _pep_level:
        return _pep_level[key]
    raw = _read(_VMPEG + "pep_" + key)
    try:
        lvl = int(raw, 16) // 256
        if not 0 <= lvl <= 256:
            raise ValueError
    except Exception:
        lvl = pep_default(key)
    _pep_level[key] = lvl
    return lvl


def pep_set(key, level):
    level = max(0, min(256, int(level)))
    ok = _write(_VMPEG + "pep_" + key, "%08X" % (level * 256))
    if ok and os.path.exists(_VMPEG + "pep_apply"):
        try:
            with open(_VMPEG + "pep_apply", "w") as f:
                f.write("1")
        except Exception:
            pass
    if ok:
        _pep_level[key] = level
    return ok


def pep_percent(key):
    return int(round(pep_get(key) * 100 / 256.0))


def pep_forget():
    _pep_level.clear()


# ─── [2026-10-31] Noise reduction / dynamic contrast: plain values ─────────
# Written as "%08X" % value (no x256), as OpenATV's VideoEnhancement does:
# block / mosquito noise reduction 0..5, dynamic contrast 0..255.
LEVELS = (u"Off", u"Low", u"Medium", u"High")
RAW = {
    "nr": ((("block_noise_reduction", "mosquito_noise_reduction")), (0, 2, 3, 5), u"Noise reduction"),
    "dyn": (("dynamic_contrast",), (0, 64, 128, 255), u"Dynamic contrast"),
}
_raw_idx = {}


def raw_available():
    return [k for k in ("nr", "dyn") if any(os.path.exists(_VMPEG + "pep_" + f) for f in RAW[k][0])]


def raw_get(key):
    return _raw_idx.get(key, 0)


def raw_set(key, idx):
    files, values, _l = RAW[key]
    idx = max(0, min(len(values) - 1, int(idx)))
    ok = False
    for f in files:
        if os.path.exists(_VMPEG + "pep_" + f):
            ok = _write(_VMPEG + "pep_" + f, "%08X" % values[idx]) or ok
    if ok and os.path.exists(_VMPEG + "pep_apply"):
        try:
            with open(_VMPEG + "pep_apply", "w") as fh:
                fh.write("1")
        except Exception:
            pass
    if ok:
        _raw_idx[key] = idx
    return ok


# ─── [2026-11-11] the rest of OpenATV's Video enhancement, per film ─────────
# Same files and formats as OpenATV's VideoEnhancement plugin: numbers written
# "%08X" % value (scaler sharpness 0..26, normal 13; auto flesh / boost blue /
# boost green 0..4; digital contour removal 0..5; normal 0), the two switches
# written "enable" / "disable"; then pep_apply. (key, label, file, max, normal);
# max None = an on/off switch. Colour space is left out on purpose: it changes
# the HDMI output format (the TV re-syncs, colours can wash out).
EXTRA = (
    ("scaler_sharpness", u"Scaler sharpness", "pep_scaler_sharpness", 26, 13),
    ("auto_flesh", u"Skin tones (auto flesh)", "pep_auto_flesh", 4, 0),
    ("blue_boost", u"Boost blue", "pep_blue_boost", 4, 0),
    ("green_boost", u"Boost green", "pep_green_boost", 4, 0),
    ("digital_contour_removal", u"Contour removal", "pep_digital_contour_removal", 5, 0),
    ("scaler_vertical_dejagging", u"Vertical anti-aliasing", "pep_scaler_vertical_dejagging", None, False),
    ("smooth", u"Smooth", "smooth", None, False),
)
_EXTRA = dict((e[0], e) for e in EXTRA)


def extra_available():
    return [(k, lbl) for k, lbl, f, _m, _n in EXTRA if os.path.exists(_VMPEG + f)]


def extra_default(key):
    return _EXTRA[key][4]


def extra_get(key):
    _k, _l, f, mx, normal = _EXTRA[key]
    raw = (_read(_VMPEG + f) or "").strip().lower()
    if mx is None:
        return raw.startswith("enable") if raw else normal
    try:
        v = int(raw, 16)
        return v if 0 <= v <= mx else normal
    except Exception:
        return normal


def extra_set(key, value):
    _k, _l, f, mx, _n = _EXTRA[key]
    if mx is None:
        ok = _write(_VMPEG + f, "enable" if value else "disable")
    else:
        ok = _write(_VMPEG + f, "%08X" % max(0, min(mx, int(value))))
    if ok and os.path.exists(_VMPEG + "pep_apply"):
        try:
            with open(_VMPEG + "pep_apply", "w") as fh:
                fh.write("1")
        except Exception:
            pass
    return ok


def extra_text(key):
    mx = _EXTRA[key][3]
    v = extra_get(key)
    if mx is None:
        return u"On" if v else u"Off"
    if mx <= 5:
        return u"Off" if not v else str(v)
    return str(v)


# ─── [2026-10-31] presets: several values at once ─────────────────────────
# (name, {pep key: level}, {raw key: level index}); keys the box lacks are skipped
# [2026-11-04] noise reduction / dynamic contrast left the menu (no visible
# effect on these streams): every preset now sets both to off
PRESETS = (
    (u"Normal", {}, {"nr": 0, "dyn": 0}),
    (u"Vivid", {"contrast": 150, "saturation": 165, "sharpness": 64}, {}),
    (u"Cinema", {"brightness": 120, "contrast": 140, "saturation": 120}, {"dyn": 0}),
    (u"Dark scenes", {"brightness": 150, "contrast": 120}, {}),
    # [2026-11-04] the box has no white-balance control: warm / cool are made
    # with a small hue turn and the colour level (a softer, warmer or a
    # crisper, cooler picture), not a true colour temperature
    (u"Warm", {"saturation": 145, "hue": 120, "brightness": 124}, {"dyn": 0}),
    (u"Cool", {"saturation": 112, "hue": 136, "contrast": 136}, {"dyn": 0}),
)


def apply_preset(i):
    """sets every value of the preset (the rest back to normal) -> [(key, level)]"""
    name, pep, raw = PRESETS[i]
    done = []
    for key, _l in pep_available():
        lvl = pep.get(key, pep_default(key))
        if pep_set(key, lvl):
            done.append((key, lvl))
    for key in raw_available():
        raw_set(key, raw.get(key, 0))
    return done
