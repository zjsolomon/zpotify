<img src="https://raw.githubusercontent.com/zjsolomon/zpotify/main/Assets/banner.png" alt="zpotify" width="640">

Spotify, entirely in your terminal. The official Spotify app never opens.

A from-scratch TUI client: hand-rolled terminal engine (no curses, no TUI
framework), its own OAuth PKCE flow, a raw stdlib Spotify Web API client, and
a real audio visualizer driven by an FFT of the PCM actually playing through
your speakers. Runtime dependencies: `numpy` and `sounddevice`. That's it.

```
 1 now playing  2 search  3 playlists  4 library  5 queue  6 devices  7 settings   ziedjohn

   Levels                                                                 █   ▀ ▄▀▀
   Avicii                                               ▀▀▀█▀ █▀▀▀▄ ▄▀▀▀▄ █▀▀ █ █▀▀ █   █
   Levels                                                ▄▀   █▄▄▄▀ █   █ █   █ █   ▀▄▄▄█
                                                        ▀▀▀▀▀ █      ▀▀▀   ▀▀ ▀ ▀       █
                                                              ▀                      ▀▀▀

        ─   ─           ─
                        ▂         ─           ┌─ UP NEXT ────────────────────────────────┐
            █         ▃ █                     │  1 Wake Me Up — Avicii                   │
        ▆   █         █ █ ▂       ▇           │  2 The Nights — Avicii                   │
        █   █ ▇       █ █ █     ▂ █           │  3 Hey Brother — Avicii                  │
        █ █ █ █     ▆ █ █ █ ▂   █ █           │  4 Waiting For Love — Avicii             │
      ▃ █ █ █ █ ▇   █ █ █ █ █   █ █ ▅         │  5 Red Lights — Tiësto                   │
      █ █ █ █ █ █   █ █ █ █ █ ▇ █ █ █         │  6 The Business — Tiësto                 │
    ▂ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ ▆       │  7 The Motto — Tiësto, Ava Max           │
    █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ ▃     │  8 Are You With Me — Lost Frequencies    │
  ▆ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ ▂   │  9 Reality — Lost Frequencies            │
  █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ ▃ │ 10 Where Are You Now — Lost Frequencies  │
  █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ █ └──────────────────────────────────────────┘

─██████████████████████████████████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░─
  Levels  Avicii — Levels
 ⏮  ⏸  ⏭  [shuffle] [repeat:off]                                      1:24 / 3:19  vol  80%
```

## How it works

zpotify runs [librespot](https://github.com/librespot-org/librespot) as a
subprocess that registers on your account as a Spotify Connect device — used
strictly as an audio faucet. Control (search, playlists, play/pause/seek)
goes through the Web API with a hand-written PKCE OAuth flow; the raw PCM
flows through zpotify, which plays it on your system output and FFTs it for
the visualizer. Everything you see and interact with is this codebase.

## Requirements

- **Spotify Premium** — Spotify only allows playback outside its official
  apps on Premium accounts.
- **macOS or Linux** — the terminal engine is POSIX-only (termios,
  SIGWINCH); Windows is not supported.
- **librespot** on your `PATH` — the Spotify Connect engine used as the audio
  source. macOS: `brew install librespot`. Linux: `cargo install librespot`
  or your distro's package.
- **PortAudio** — the audio output backend behind `sounddevice`. The macOS
  wheels bundle it; on Linux install it first (`sudo apt install
  libportaudio2` on Debian/Ubuntu, `portaudio` elsewhere).
- **Python 3.12+** — only if you install with pip or pipx; `uv` fetches an
  interpreter on its own.
- A free Spotify developer app — the first-run wizard walks you through
  creating one.
- A terminal with mouse support and ideally truecolor (iTerm2, Ghostty,
  WezTerm, Kitty, Terminal.app…). Anything else gets the nearest 256-color
  palette; force a mode with `ZPOTIFY_COLOR=truecolor` or `ZPOTIFY_COLOR=256`
  (handy under tmux).

## Install

zpotify is on PyPI as [`zpotify`](https://pypi.org/project/zpotify/). Use
whichever Python tool you already have — each of these gives you a `zpotify`
command in an isolated environment:

```sh
# uv — recommended; also handles the Python version for you
uv tool install zpotify

# pipx
pipx install zpotify

# pip — inside a virtual environment you manage (Python 3.12+)
python3 -m venv ~/.venvs/zpotify
~/.venvs/zpotify/bin/pip install zpotify     # then run ~/.venvs/zpotify/bin/zpotify

# or run it once without installing anything
uvx zpotify
```

Upgrading and removing follow the same tool:

```sh
uv tool upgrade zpotify      # pipx upgrade zpotify   / pip install -U zpotify
uv tool uninstall zpotify    # pipx uninstall zpotify / rm -rf ~/.venvs/zpotify
```

**From a git checkout:**

```sh
git clone https://github.com/zjsolomon/zpotify && cd zpotify
uv run zpotify                  # run straight from the source tree
uv tool install --editable .    # or install globally, linked to src/ so edits apply live
```

## Run

```sh
zpotify          # first run launches the setup wizard, then the app
zpotify doctor   # health check: librespot, logins, audio device, Premium, color mode
zpotify auth     # redo the Spotify login (e.g. after a "session expired" message)
```

Everything zpotify stores lives in `~/.config/zpotify/` (`config.json`,
`tokens.json`, and librespot's cache); override the location with
`ZPOTIFY_CONFIG_DIR`. Delete the directory for a full reset.

**→ Full setup walkthrough, key reference, and troubleshooting:
[docs/USER_GUIDE.md](https://github.com/zjsolomon/zpotify/blob/main/docs/USER_GUIDE.md)**

## Keys

`space` play/pause · `n`/`b` next/prev · `,`/`.` seek ±10s · `+`/`-` volume ·
`/` floating search from anywhere (`enter` searches, `/` or `esc` closes) ·
`1-7` views (7 = settings) · `tab`/`shift+tab` cycle tabs · `j`/`k`/`h`/`l` vim
navigation in views ·
`enter` play · `a` queue · `s` shuffle · `r` repeat · `v` visualizer · `?` help ·
`q` quit — plus full mouse support (click rows/tabs/buttons, scroll wheel,
click the progress bar to seek).

## Settings

The settings view (`7`) persists to `config.json` and applies most changes
live:

| Setting | Options |
|---|---|
| **streaming quality** | 96 / 160 / 320 kbps (restarts the player) |
| **crossfade** | off, 1–12 s — see below |
| **pause/resume fade** | on / off — a short fade instead of a hard cut |
| **volume normalization** | on / off — similar loudness across tracks (restarts the player) |
| **visualizer** | spectrum / wave / off — the default for the now-playing view |
| **theme** | 12 accent colors — see below |

### Crossfade

Crossfade (off by default) blends each track's ending into the start of the
next. It applies only when a track advances naturally — skips, picks and
seeks always cut clean — and the boundary is anchored to librespot's own
end-of-track event, so the blend starts exactly where the outgoing track
really ends rather than at a guess.

### Themes

12 accent colors — green (default), cyan, blue, teal, lime, yellow, orange,
red, pink, magenta, purple, white — re-skin the tabs, bars, highlights, and
visualizer live.

## Project layout

```
src/zpotify/
  term/       terminal engine: raw mode, diff renderer, key/mouse decoding, widgets
  auth.py     OAuth 2.0 PKCE against accounts.spotify.com (stdlib only)
  api.py      Spotify Web API client (urllib), models in models.py
  player/     librespot subprocess, PCM ring buffer → sounddevice, FFT analysis
  ui/         event loop, seven views, player bar, overlays, theming
tests/        170+ unit tests: input decoding, rendering, API parsing, audio, FFT
```

Want to understand the internals? There's a
[codebase textbook](https://github.com/zjsolomon/zpotify/blob/main/codebase_textbook/index.html)
— a self-contained HTML book (seven chapters, 30 exercises with solutions)
covering the two-channel architecture, the terminal engine, PKCE, the ring
buffer, crossfade, and the event loop. Download it and open it in a browser.

## Development

```sh
uv run pytest -q              # test suite (no network or terminal needed)
uv run zpotify doctor         # end-to-end smoke test against the real stack
uv run python scripts/readme_mock.py   # regenerate the UI mock above
```

Releases are tagged `vX.Y.Z` and published to PyPI by GitHub Actions via
trusted publishing — no tokens involved.

## License

[MIT](https://github.com/zjsolomon/zpotify/blob/main/LICENSE)
