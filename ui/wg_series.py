# -*- coding: utf-8 -*-
"""WG Local Player -- series helpers.

Decide whether a folder is a series, order its episodes naturally (so Episode 2
sorts before Episode 10), and find the next episode to watch (the first one not
finished). "Resume series" then plays the ordered list from that point, and the
player's own auto-advance carries on through the rest.
"""
import os
import re

_EP_RE = re.compile(r"(s\d{1,2}[\s._-]*e\d{1,3}|\b\d{1,2}x\d{1,3}\b|"
                    r"\be\d{1,3}\b|\bep(?:isode)?[\s._-]*\d{1,3}\b|"
                    r"\bالحلقة\b|\bحلقة\b)", re.IGNORECASE | re.UNICODE)


def _natkey(name):
    """natural sort key: split digits so '2' < '10'."""
    parts = re.split(r"(\d+)", name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def episode_sort(paths):
    return sorted(paths, key=lambda p: _natkey(os.path.basename(p)))


def is_episode_name(name):
    return bool(_EP_RE.search(os.path.basename(name or "")))


def looks_like_series(paths):
    """True when the folder plausibly holds episodes: at least two video files
    and at least two of them carry an episode marker (SxxEyy, 1x02, E03, حلقة…)."""
    eps = [p for p in paths if is_episode_name(p)]
    return len(paths) >= 2 and len(eps) >= 2


def next_unwatched(paths):
    """Index (into the episode-sorted list) of the first episode that is not
    finished, or 0 if every one is watched. Returns (sorted_list, index)."""
    ordered = episode_sort(paths)
    try:
        from ..player.nova.plugin_state import is_watched
    except Exception:
        return ordered, 0
    for i, p in enumerate(ordered):
        if not is_watched(p):
            return ordered, i
    return ordered, 0
