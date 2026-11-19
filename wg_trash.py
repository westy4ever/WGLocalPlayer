# -*- coding: utf-8 -*-
"""WG Local Player -- a reversible trash for deletes.

Deleting a file moves it (and, for a recording, its .meta/.ap/.sc/.cuts/.eit
companions) into a ".wglp_trash" folder at the top of the same storage mount,
so the move is an atomic rename on the same filesystem -- never a slow/risky
copy of a multi-GB recording. A small index.json in that folder remembers each
item's original path so it can be restored. "Empty trash" deletes for good.
"""
import json
import os
import time

from .wg_play import recording_companions

_TRASH_NAME = ".wglp_trash"


def _mount_of(path):
    p = os.path.abspath(path)
    while p and p != "/" and not os.path.ismount(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p or "/"


def trash_dir(ref_path):
    return os.path.join(_mount_of(ref_path), _TRASH_NAME)


def _index_path(tdir):
    return os.path.join(tdir, "index.json")


def _read_index(tdir):
    try:
        with open(_index_path(tdir)) as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_index(tdir, items):
    try:
        tmp = _index_path(tdir) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(items, f)
        os.rename(tmp, _index_path(tdir))
    except Exception:
        pass


def move_to_trash(path):
    """Move a media file + its recording companions into the trash.
    Returns True on success (the main file moved)."""
    if not path or not os.path.isfile(path):
        return False
    tdir = trash_dir(path)
    try:
        if not os.path.isdir(tdir):
            os.makedirs(tdir)
    except Exception:
        return False
    stamp = "%d_%d" % (int(time.time()), os.getpid() % 100000)
    group = [path] + [c for c in recording_companions(path) if os.path.isfile(c)]
    moved = []
    main_stored = None
    for src in group:
        stored_name = stamp + "__" + os.path.basename(src)
        dst = os.path.join(tdir, stored_name)
        try:
            os.rename(src, dst)                     # same mount -> atomic
            moved.append({"orig": src, "stored": stored_name})
            if src == path:
                main_stored = stored_name
        except Exception:
            # roll back what we moved so we never half-delete a recording
            for m in moved:
                try:
                    os.rename(os.path.join(tdir, m["stored"]), m["orig"])
                except Exception:
                    pass
            return False
    if main_stored is None:
        return False
    items = _read_index(tdir)
    items.append({"id": stamp, "orig": path, "label": os.path.basename(path),
                  "ts": int(time.time()), "parts": moved})
    _write_index(tdir, items)
    return True


def list_trash(ref_path):
    """Entries in the trash of ref_path's mount, newest first."""
    tdir = trash_dir(ref_path)
    items = [it for it in _read_index(tdir)
             if os.path.isfile(os.path.join(tdir, it.get("parts", [{}])[0].get("stored", "")))]
    items.sort(key=lambda it: it.get("ts", 0), reverse=True)
    return items


def restore(ref_path, entry_id):
    """Move an entry's files back to their original locations."""
    tdir = trash_dir(ref_path)
    items = _read_index(tdir)
    keep, done = [], False
    for it in items:
        if it.get("id") != entry_id:
            keep.append(it)
            continue
        for part in it.get("parts", []):
            src = os.path.join(tdir, part.get("stored", ""))
            dst = part.get("orig", "")
            try:
                d = os.path.dirname(dst)
                if d and not os.path.isdir(d):
                    os.makedirs(d)
                if os.path.isfile(src):
                    os.rename(src, dst)
            except Exception:
                pass
        done = True
    _write_index(tdir, keep)
    return done


def empty_trash(ref_path):
    """Delete every trashed file for good. Returns how many entries cleared."""
    tdir = trash_dir(ref_path)
    items = _read_index(tdir)
    n = 0
    for it in items:
        for part in it.get("parts", []):
            try:
                p = os.path.join(tdir, part.get("stored", ""))
                if os.path.isfile(p):
                    os.remove(p)
            except Exception:
                pass
        n += 1
    _write_index(tdir, [])
    return n
