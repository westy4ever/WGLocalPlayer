# -*- coding: utf-8 -*-
"""WG Local Player -- the Settings screen.

Reads/writes the player engine's own settings (kept in the plugin's state file
via plugin_state._get_config/_set_config), plus the two Enigma2-config values
(theme colour, start folder). Reachable from the plugin/extensions menu and
from MENU in the browser.
"""
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Components.config import (config, getConfigListEntry, NoSave,
                               ConfigSelection, ConfigText, ConfigInteger)

from ..player.nova.plugin_state import _get_config, _set_config
from ..player.nova.plugin_gridlist import scale_skin_xml, grow_skin_xml


def _b(v, default):
    return str(_get_config(v, default) or default)


class WGLocalPlayerSetup(Screen, ConfigListScreen):
    skin = scale_skin_xml(grow_skin_xml("""
    <screen name="WGLocalPlayerSetup" position="center,center" size="1000,700" title="WG Local Player — Settings">
        <widget name="config" position="30,24" size="940,560" scrollbarMode="showOnDemand" itemHeight="50" font="Regular;30" />
        <eLabel position="30,600" size="940,2" backgroundColor="#243244" />
        <widget source="key_red" render="Label" position="30,616" size="180,44" font="Regular;26" foregroundColor="#E5484D" valign="center" />
        <widget source="key_green" render="Label" position="220,616" size="180,44" font="Regular;26" foregroundColor="#22C55E" valign="center" />
        <widget name="help" position="410,616" size="560,44" font="Regular;22" foregroundColor="#7E93AD" valign="center" />
    </screen>
    """, 1760, 1000))

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle("WG Local Player — Settings")
        try:
            from .. import plugin as _p
            _p._setup_config()
        except Exception:
            pass
        wlp = config.plugins.wglocalplayer

        # transient UI objects for the engine-state settings (persisted on save)
        self.c_textsize = NoSave(ConfigSelection(
            default=_b("text_size", "normal").lower(),
            choices=[("normal", "Normal"), ("large", "Large")]))
        self.c_anim = NoSave(ConfigSelection(
            default=_b("anim_mode", "full").lower(),
            choices=[("full", "Full"), ("light", "Light"), ("off", "Off")]))
        try:
            _skip = int(_get_config("skip_intro_secs", "90") or 90)
        except Exception:
            _skip = 90
        self.c_skip = NoSave(ConfigInteger(default=max(10, min(600, _skip)), limits=(10, 600)))
        self.c_autonext = NoSave(ConfigSelection(
            default=("true" if _b("next_episode_prompt", "true").lower() == "true" else "false"),
            choices=[("true", "Yes"), ("false", "No")]))
        self.c_delay = NoSave(ConfigSelection(
            default=str(int(_get_config("next_episode_delay", "10") or 10)),
            choices=[("5", "5 seconds"), ("10", "10 seconds"), ("15", "15 seconds"),
                     ("20", "20 seconds"), ("30", "30 seconds")]))
        self.c_subs = NoSave(ConfigText(default=_b("subtitle_langs", "ar,en"), fixed_size=False))
        self.c_tmdb = NoSave(ConfigText(default=_b("tmdb_api_key", ""), fixed_size=False))

        entries = [
            getConfigListEntry("Theme colour", wlp.player_theme_colour),
            getConfigListEntry("Text size", self.c_textsize),
            getConfigListEntry("Animations", self.c_anim),
            getConfigListEntry("Skip-intro jump (seconds)", self.c_skip),
            getConfigListEntry("Auto-play next episode", self.c_autonext),
            getConfigListEntry("Next-episode countdown (seconds)", self.c_delay),
            getConfigListEntry("Subtitle languages (e.g. ar,en)", self.c_subs),
            getConfigListEntry("TMDb API key (blank = reuse WG Media Player's)", self.c_tmdb),
            getConfigListEntry("Browser start folder", wlp.start_dir),
            getConfigListEntry("Browser sort order", wlp.browse_sort),
            getConfigListEntry("Delete uses", wlp.delete_mode),
            getConfigListEntry("Auto subtitles when none", wlp.auto_subs),
            getConfigListEntry("Auto-skip marked sections (ad breaks)", wlp.auto_skip_cuts),
        ]
        ConfigListScreen.__init__(self, entries, session=session)
        self["key_red"] = StaticText("Cancel")
        self["key_green"] = StaticText("Save")
        self["help"] = Label("←/→ change    GREEN save    RED cancel")
        self["setupActions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {"cancel": self.keyCancel, "red": self.keyCancel,
             "green": self.keySave, "save": self.keySave}, -2)

    def keySave(self):
        _set_config("text_size", self.c_textsize.value)
        _set_config("anim_mode", self.c_anim.value)
        _set_config("skip_intro_secs", str(int(self.c_skip.value)))
        _set_config("next_episode_prompt", self.c_autonext.value)
        _set_config("next_episode_delay", self.c_delay.value)
        _set_config("subtitle_langs", (self.c_subs.value or "").strip() or "ar,en")
        _tmdb = (self.c_tmdb.value or "").strip()
        _set_config("tmdb_api_key", _tmdb)          # blank re-enables reuse of another plugin's key
        try:
            config.plugins.wglocalplayer.player_theme_colour.save()
            config.plugins.wglocalplayer.start_dir.save()
            config.plugins.wglocalplayer.browse_sort.save()
            config.plugins.wglocalplayer.delete_mode.save()
            config.plugins.wglocalplayer.auto_subs.save()
            config.plugins.wglocalplayer.auto_skip_cuts.save()
            from Components.config import configfile
            configfile.save()
        except Exception:
            pass
        self.close(True)

    def keyCancel(self):
        for x in self["config"].list:
            try:
                x[1].cancel()
            except Exception:
                pass
        self.close(False)
