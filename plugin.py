# -*- coding: utf-8 -*-
"""WG Local Player -- a standalone local media player for OpenATV.

Plays local audio, movies and series (a folder of episodes) with the Nova
player engine: subtitles (external + embedded + offset studio), TMDb artwork,
resume, watched tracking and the "Up next" auto-advance. Audio gets its own
player (tags, cover art, playlist, shuffle, resume).

Self-contained: it does NOT require WG File Manager or WG Media Player. It
keeps its own state (/etc/enigma2/wglocalplayer*.json), its own poster cache
(/tmp/wglp_posters) and its own log (/tmp/wglocalplayer.log), so it never
clashes with the other WG plugins. A TMDb key, if present, is read from
/etc/enigma2/wglocalplayer_api_keys.conf (or reused from an installed WG
Media Player / WG File Manager), never from the repo.

Launch it from the plugin menu, the extensions menu, or bind it to a remote
button in Setup > Hotkey.
"""

from Plugins.Plugin import PluginDescriptor

_DESC = "Play local audio, movies and series: subtitles, TMDb artwork, resume, auto-next."


def _setup_config():
    """Create config.plugins.wglocalplayer once (its own namespace)."""
    from Components.config import (config, ConfigSubsection, ConfigSelection,
                                   ConfigYesNo, ConfigText)
    if hasattr(config.plugins, "wglocalplayer"):
        return config.plugins.wglocalplayer
    config.plugins.wglocalplayer = ConfigSubsection()
    wlp = config.plugins.wglocalplayer
    wlp.player_theme_colour = ConfigSelection(default="blue", choices=[
        ("blue", "Blue"), ("gold", "Gold"), ("green", "Green"), ("red", "Red")])
    wlp.start_dir = ConfigText(default="/media/", fixed_size=False)
    wlp.next_episode_prompt = ConfigYesNo(default=True)
    wlp.browse_sort = ConfigSelection(default="name", choices=[
        ("name", "Name"), ("date", "Date (newest first)"), ("size", "Size (largest first)")])
    wlp.delete_mode = ConfigSelection(default="trash", choices=[
        ("trash", "Move to trash (restorable)"), ("permanent", "Delete permanently")])
    wlp.auto_subs = ConfigSelection(default="ask", choices=[
        ("off", "Off"), ("ask", "Ask to search online"),
        ("auto", "Download automatically")])
    wlp.auto_skip_cuts = ConfigYesNo(default=True)
    return wlp


# config exists as soon as this module is imported (enigma2 imports it to call
# Plugins()), so the player engine and settings can read it from the start.
try:
    _setup_config()
except Exception:
    pass


def main(session, **kwargs):
    _setup_config()
    # [Phase 1.5] when bound to a hotkey and pressed over a selected recording /
    # media file (Movie List, a file browser, or what's playing), play THAT;
    # otherwise open the media browser.
    try:
        from .wg_play import selected_media_path, play_media
        path = selected_media_path(session)
        if path and play_media(session, path):
            return
    except Exception:
        pass
    from .ui.wg_browser import WGLocalPlayerBrowser
    session.open(WGLocalPlayerBrowser)


def open_settings(session, **kwargs):
    _setup_config()
    from .ui.wg_setup import WGLocalPlayerSetup
    session.open(WGLocalPlayerSetup)


def play_movie(session, service=None, **kwargs):
    """[Phase 2] 'Play with WG Player' in the box's Movie List: the Movie List
    hands us the selected recording's service reference -- play that file."""
    _setup_config()
    try:
        import os
        from .wg_play import play_media, _path_from
        path = _path_from(service)
        if path and os.path.isfile(path) and play_media(session, path):
            return
    except Exception:
        pass
    # nothing playable (or an odd selection): fall back to the browser
    from .ui.wg_browser import WGLocalPlayerBrowser
    session.open(WGLocalPlayerBrowser)


def Plugins(**kwargs):
    _setup_config()
    descs = [
        # Plugins menu
        PluginDescriptor(name="WG Local Player", description=_DESC,
                         where=PluginDescriptor.WHERE_PLUGINMENU,
                         icon="plugin.png", fnc=main),
        # Extensions menu -- this also makes it assignable in Setup > Hotkey
        PluginDescriptor(name="WG Local Player", description=_DESC,
                         where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main),
        # Settings in the plugin menu
        PluginDescriptor(name="WG Local Player — Settings",
                         description="WG Local Player settings",
                         where=PluginDescriptor.WHERE_PLUGINMENU,
                         icon="plugin.png", fnc=open_settings),
    ]
    # Movie List context: "Play with WG Player" on the selected recording.
    # Guarded -- not every image exposes WHERE_MOVIELIST.
    if hasattr(PluginDescriptor, "WHERE_MOVIELIST"):
        descs.append(PluginDescriptor(
            name="Play with WG Player", description="Play this recording in WG Local Player",
            where=PluginDescriptor.WHERE_MOVIELIST, fnc=play_movie))
    return descs
