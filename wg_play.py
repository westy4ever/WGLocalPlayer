# -*- coding: utf-8 -*-
"""WG Local Player -- shared launch helpers.

play_media(session, path)       play one file (video -> Nova player + folder as
                                episodes; audio -> audio player + folder playlist)
selected_media_path(session)    the media file the user has selected right now
                                (Movie List entry, a file list, or what's playing),
                                so a bound hotkey can play it -- else None
"""
import os

from .constants import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS


def recording_companions(path):
    """the sidecar files an Enigma2 recording owns (.ts.meta/.ap/.sc/.cuts and
    <name>.eit); empty for anything that is not a .ts"""
    if not path or not path.lower().endswith(".ts"):
        return []
    return [path + s for s in (".meta", ".ap", ".sc", ".cuts")] + [os.path.splitext(path)[0] + ".eit"]


def delete_with_companions(path):
    """delete a media file and, for a recording, the parts it owns -- best effort"""
    for p in [path] + recording_companions(path):
        try:
            if os.path.isfile(p):
                os.remove(p)
        except Exception:
            pass


def play_media(session, path):
    """Start playback for one media file. Returns True if something was opened."""
    if not path or not os.path.isfile(path):
        return False
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTENSIONS:
        from .player import play_file
        play_file(session, path)
        return True
    if ext in AUDIO_EXTENSIONS:
        folder = os.path.dirname(path)
        try:
            tracks = sorted(
                os.path.join(folder, n) for n in os.listdir(folder)
                if os.path.splitext(n)[1].lower() in AUDIO_EXTENSIONS and not n.startswith("."))
        except Exception:
            tracks = [path]
        if path not in tracks:
            tracks = [path]
        from .ui.audio_player import AudioPlaylistPlayer
        session.open(AudioPlaylistPlayer, tracks, tracks.index(path), None)
        return True
    return False


def _path_from(sel):
    """a file path out of whatever a screen's selection returns: an
    eServiceReference, an absolute path string, or a tuple/list holding one.

    A tuple is often (displayText, serviceref) or (serviceref, info), so a
    service reference is preferred over a bare string; a string counts only
    when it is an absolute path, never a label like "My recording"."""
    if sel is None:
        return None
    if isinstance(sel, str):
        return sel if sel.startswith("/") else None
    if isinstance(sel, (tuple, list)):
        for item in sel:                           # a real service reference first
            if getattr(item, "getPath", None) is not None:
                p = _path_from(item)
                if p:
                    return p
        for item in sel:                           # then anything path-like
            p = _path_from(item)
            if p:
                return p
        return None
    getpath = getattr(sel, "getPath", None)        # eServiceReference
    if callable(getpath):
        try:
            p = getpath()
            return p or None
        except Exception:
            return None
    return None


def selected_media_path(session):
    """The media file the user has selected in the current screen, or None.

    Tries, in order: the top screen's current selection (Movie List, file
    browsers), then the currently-playing service if it is a file (a recording
    or a media file, never live DVB -- those have no path). Everything is
    guarded, so an unexpected screen just yields None and the caller opens the
    browser instead.
    """
    try:
        cur = getattr(session, "current_dialog", None)
    except Exception:
        cur = None
    for getter in ("getCurrent", "getCurrentSelection"):
        fn = getattr(cur, getter, None)
        if not callable(fn):
            continue
        try:
            path = _path_from(fn())
        except Exception:
            path = None
        if path and os.path.isfile(path) and _is_media(path):
            return path
    # what's playing (a recording / media file, not live TV)
    try:
        ref = session.nav.getCurrentlyPlayingServiceReference()
        path = _path_from(ref)
        if path and os.path.isfile(path) and _is_media(path):
            return path
    except Exception:
        pass
    return None


def _is_media(path):
    return os.path.splitext(path or "")[1].lower() in tuple(VIDEO_EXTENSIONS) + tuple(AUDIO_EXTENSIONS)
