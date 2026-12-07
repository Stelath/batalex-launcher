# batalex-launcher

An Apple TV-style application launcher for Linux (and anything else Qt runs on):
fullscreen rows of squircle app tiles under a big cinematic hero picture, with
a shuffle screensaver that kicks in when you're not using it.

Inspired by [flex-launcher](https://github.com/complexlogic/flex-launcher),
reimagined with the tvOS look *and* motion.

| Home screen | Screensaver |
| --- | --- |
| ![Home screen](docs/screenshot-home.png) | ![Screensaver](docs/screenshot-screensaver.png) |

## Features

- **Authentic tvOS look** — full-screen *hero* artwork with the first app row
  overlapping it like the tvOS Dock, continuous-corner ("squircle") tiles,
  subtle gloss, dark background, big typography.
- **Authentic tvOS motion** — focus pops icons from 300×180 to 370×222
  (Apple's own metrics, ~1.23×) with a spring curve, a soft black shadow,
  and **pointer parallax tilt**: the focused tile rotates gently towards the
  pointer while its artwork drifts the other way. Tiles also compress when
  pressed, and rows scroll with eased animations.
- **Fully configurable** — one YAML file: your rows, your apps, your colors,
  your timers. Apps launch *any* shell command or script.
- **Screensaver** — after 1 minute 30 seconds of no input (configurable), a
  fullscreen screensaver shuffles through folders of your photos and videos,
  showing each for a minute (configurable). Photos get a slow Ken Burns
  pan/zoom; videos play muted. Any key press, click or mouse movement returns
  to the launcher. A big shadowed clock stays readable over bright photos.
- **Big picture = screensaver library** — the hero on the home screen pulls
  from the same media folders and crossfades on the same cycle.
- **Rectangular app icons** — every app has a wide rectangular image (5:3,
  like tvOS), masked with squircle corners. Ships with generated demo icons;
  missing icons fall back to a generated initial tile.
- **Desktop & Exit tiles** — built-in actions to drop back to the desktop
  (minimizes the launcher and can run a "show desktop" command) or quit the
  launcher entirely. `Esc` quits too (configurable).
- **App-friendly launching** — the launcher hides while an app runs and comes
  back when it exits.
- **TV-friendly** — hides the mouse cursor after a few seconds, works with
  keyboard, mouse, and remotes that send keystrokes.

### tvOS references used

- App icon metrics: unfocused **300×180**, focused **370×222** (5:3),
  system-applied continuous corner mask
  ([Apple tvOS icon specs](https://learn.microsoft.com/en-us/previous-versions/xamarin/ios/tvos/app-fundamentals/icons-images)).
- Layout: **90pt** side / **60pt** top-bottom safe areas at 1080p; full-screen
  Top Shelf artwork behind the Dock
  ([WWDC19 "Mastering the Living Room with tvOS"](https://developer.apple.com/videos/play/wwdc2019/211/),
  [Apple HIG — Top Shelf](https://developer.apple.com/design/human-interface-guidelines/top-shelf)).
- Focus & parallax: `UIInterpolatingMotionEffect`-style tilt/shift
  ([Creating Focus Effects in tvOS](https://devsign.co/notes/custom-focus-effects-in-tvos),
  [Creating Layered Images](https://developer.apple.com/library/archive/documentation/General/Conceptual/AppleTV_PG/CreatingParallaxArtwork.html)).

## Requirements

- Python 3.10+
- [PySide6](https://doc.qt.io/qtforpython/) (Qt for Python) and PyYAML — see
  `requirements.txt`. Qt Multimedia ships with its own **FFmpeg** backend, so
  photos *and* videos work without installing anything else.

## Quick start

```bash
git clone https://github.com/Stelath/batalex-launcher.git
cd batalex-launcher

python3 -m venv .venv          # any Python 3.10+ works
source .venv/bin/activate
pip install -r requirements.txt

./run.sh                       # fullscreen launcher
# or:
python -m batalex_launcher --windowed   # handy for development
```

On first run the bundled `config/config.yaml` is copied to
`~/.config/batalex-launcher/config.yaml` (asset paths are rewritten to
absolute ones) — **edit that file** to add your own apps, then restart the
launcher.

## Controls

| Input | Action |
| --- | --- |
| Arrow keys / mouse hover | Move focus (hover also tilts the focused tile) |
| Enter / Space / left click | Launch the focused app |
| Mouse wheel | Scroll a row horizontally |
| Any input on the screensaver | Back to the launcher |
| `Esc` | Quit the launcher (see `esc_action`) |

## Configuration

Everything lives in `~/.config/batalex-launcher/config.yaml`. The bundled
[`config/config.yaml`](config/config.yaml) is heavily commented; the short
version:

```yaml
launcher:
  idle_seconds: 90            # screensaver delay (1 min 30 s)
  cursor_hide_seconds: 3
  desktop_command: ""         # e.g. "wmctrl -k on" for the Desktop tile
  hide_on_launch: true        # hide launcher while an app runs
  restore_on_exit: true       # come back when the app exits
  esc_action: exit            # exit | desktop | none

appearance:
  background: "#000000"
  text: "#f5f5f7"
  accent: "#2997ff"
  tile_width: 300             # tvOS: 300x180 unfocused...
  tile_height: 180
  tile_gap: 60
  corner_style: squircle      # squircle (tvOS) | rounded
  focus_zoom: 1.2333          # ...370x222 focused
  focus_tilt: 5.0             # pointer parallax, degrees (0 disables)
  side_margin: 90             # tvOS safe-area margin

hero:
  height_ratio: 0.66          # big picture height (fraction of window)
  dock_overlap: 210           # rows overlap the hero, like the tvOS Dock
  cycle_seconds: 60

screensaver:
  enabled: true
  cycle_seconds: 60           # each photo/video shows for a minute
  shuffle: true
  show_clock: true
  clock_24h: true
  media_dirs:                 # folders scanned recursively (hidden dirs skipped)
    - "~/Pictures/screensaver"
    - "/run/media/you/My USB" # e.g. a USB drive full of photos/videos

rows:
  - title: ""                 # empty title = no label, like the Dock
    items:
      - name: Firefox
        icon: "~/.local/share/batalex-launcher/icons/firefox.png"
        command: "firefox"          # any shell command / script
  - title: System
    items:
      - name: Desktop
        action: desktop             # built-in: minimize to desktop
      - name: Exit
        action: exit                # built-in: quit the launcher
```

### App entries

Each item needs a `name` and either a `command` or an `action`:

- `command` — any shell command, e.g. `"kodi"`, `"~/scripts/start-game.sh"`,
  `"env FOO=1 ./my-app --flag"`. Run through `sh -c`.
- `action` — built-in behavior: `desktop` (minimize the launcher and
  optionally run `launcher.desktop_command`), `exit` (quit the launcher),
  `screensaver` (preview the screensaver immediately).
- `icon` — path to a **rectangular image** (5:3 recommended, at least
  600×360; PNG/JPEG/WebP). Relative paths resolve against the config file's
  directory; `~` and `$VARS` work. Missing/invalid icons render as a colored
  tile with the app's initial.

### The hero (big picture)

The hero uses the same media library as the screensaver by default
(`screensaver.media_dirs`); give `hero.media_dirs` its own list to override.
Photos crossfade and pan/zoom; videos play muted. `hero.cycle_seconds`
defaults to 60, so the big picture shuffles every minute.

## Running at boot / as a TV shell

For a dedicated TV box, run the launcher instead of (or before) a desktop
session. Examples:

**Desktop autostart** — add `batalex-launcher` to your DE's startup
applications.

**Kiosk with Openbox** — `~/.config/openbox/autostart`:

```sh
xset -dpms s off              # let the launcher handle idling, not the DPMS
batalex-launcher &
```

**Systemd user session** — a `~/.config/systemd/user/batalex-launcher.service`
with `ExecStart=/path/to/batalex-launcher/.venv/bin/python -m batalex_launcher`
works too.

## Development

```bash
python tests/smoke.py                    # offscreen functional checks
python tools/generate_assets.py          # regenerate bundled demo artwork
python -m batalex_launcher --screenshot /tmp/home.png          # render tests
python -m batalex_launcher --screensaver-shot /tmp/saver.png
```

Layout: `batalex_launcher/config.py` (YAML → dataclasses), `media.py` (media
scanning), `media_widgets.py` (Ken Burns/crossfade/video/cyclers/clocks),
`widgets.py` (squircle/parallax tiles & rows), `hero.py`, `screensaver.py`,
`mainwindow.py`, `__main__.py`.

## Troubleshooting

- **Wayland quirks** — minimizing a fullscreen window is WM-dependent; the
  `desktop` action may need a `desktop_command` (e.g. `wmctrl -k on` on X11).
- **USB drives** — point `screensaver.media_dirs` at the mount point
  (e.g. `/run/media/$USER/My USB`); every photo/video below it is picked up
  recursively. Unplugging the drive just removes those items on the next
  cycle.
- **Slow focus animations** — reduce the number of tiles per row, or set
  `appearance.focus_tilt: 0` and `corner_style: rounded` on low-power devices.

## License

[MIT](LICENSE)
