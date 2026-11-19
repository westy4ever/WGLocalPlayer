# WG Local Player

A standalone local media player for OpenATV (Enigma2) — plays local **audio,
movies and series** with the Nova player engine, independent of WG File Manager
and WG Media Player.

## Features (Phase 1)
- **Video**: the full Nova player — subtitles (external SRT + embedded tracks +
  offset studio), **TMDb** artwork matched from the filename, resume points,
  watched tracking, and the **"Up next"** auto-advance (poster at ~90%, no
  countdown, plays the next file at the end).
- **Series**: a folder of episodes plays in order; next/previous file; auto-next.
- **Audio**: its own player — ID3 tags, embedded cover art / folder art,
  playlist, shuffle, resume.
- **Media browser**: recordings show their **EPG title** (not the raw filename).
  YELLOW multi-selects (YELLOW-hold = select all/clear); GREEN plays the
  selection as a playlist; BLUE deletes it (a recording loses its companion
  parts too); OK plays one file; RED plays the whole folder.
- **Settings screen** (MENU in the browser, or the plugin menu): theme, text size,
  animations, skip-intro, auto-next + countdown, subtitle languages, TMDb key,
  start folder.
- **Launch** from the plugin menu, the extensions menu, or bind it to a remote
  button in **Setup → Hotkey**.

## Self-contained
Requires neither WG File Manager nor WG Media Player. It keeps its **own**:
- state — `/etc/enigma2/wglocalplayer.json`, `/etc/enigma2/wglocalplayer_audio.json`
- poster cache — `/tmp/wglp_posters`
- log — `/tmp/wglocalplayer.log`
- config — `config.plugins.wglocalplayer`

A TMDb key (optional) is read from `/etc/enigma2/wglocalplayer_api_keys.conf` or
the bundled `api_keys.conf`, **or reused** from an installed WG Media Player /
WG File Manager. Keys are never committed to the repo.

## Install
Copy the plugin to `/usr/lib/enigma2/python/Plugins/Extensions/WGLocalPlayer/`
and restart the GUI.

## Tests
```
python3 tests/run_checks.py
```
Imports every module with Enigma2 faked, checks the player facade, the plugin
descriptors (incl. the hotkey-assignable extensions entry), core logic, and that
all state/cache/log/config are isolated under the plugin's own namespace.

## Roadmap
- **Phase 1** (done) — standalone local player: audio / movies / series, hotkey launch.
- **Phase 1.5** (done) — a bound hotkey plays the **currently-selected** recording /
  media file (Movie List, a file browser, or what's playing); otherwise it opens
  the media browser.
- **Phase 2** (done) — recordings as first-class: EPG title in the player and
  the browser list, resume from the box's own position (`.ts.cuts`), a "Play
  with WG Player" entry in the Movie List, and multi-select (play as a playlist
  / delete) in the browser.
- **Phase 3** (optional, higher-risk) — DVB-specific parity: cut editor,
  teletext / DVB subtitles, timeshift.

Not built: full default-player interception of enigma2 core (fragile across
OpenATV updates) — integration is via the Hotkey system instead.
