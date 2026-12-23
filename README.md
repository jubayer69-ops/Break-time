# break-timer

[![CI](https://github.com/jubayer69-ops/Break-time/actions/workflows/ci.yml/badge.svg)](https://github.com/jubayer69-ops/Break-time/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](#installation)

> **An hourly, attention-grabbing break reminder for desk workers.**

`break-timer` fills the seat with a full-screen, blinking, beeping reminder every
hour of your working day: stand up, walk, do a light stretch and drink water.
It ships as a single standard-library Python package (Tkinter only), works on
Windows (primary), macOS and Linux, and keeps its configuration and CSV log in
your user data folder - never in the repository.

## Demo

> **Screenshot / GIF placeholder** - replace `assets/screenshot.png` with your own
> capture (or `assets/demo.gif`) and delete this line.

![break-timer alert](assets/screenshot.png)

The control panel that stays out of the way until you need it:

![break-timer control panel](assets/panel.png)

## Features

- **Hourly reminders derived from your config** - with a 09:30 start and a
  60 minute interval you get 10:30, 11:30, ... 17:30, and never a reminder at
  `END_TIME`.
- **Impossible-to-miss alert** - borderless, always-on-top full-screen overlay on
  *every* monitor, blinking red/dark red every 0.5 s, huge `BREAK TIME!` headline
  and a big countdown, plus a repeating beep (`winsound` on Windows, terminal bell
  or system sound elsewhere).
- **Serious about the break** - `Alt+F4` and the window close button do nothing;
  holding **Esc for 3 seconds** is the documented emergency exit.
- **Break actions** - *I'm taking my break* (stops blink + sound, starts the
  5:00 countdown, soft chime + "Back to work!" at the end), *Snooze 5 min*
  (max 2 per reminder) and *Skip this one*.
- **Rotating coaching** - 10 light exercises (neck rolls, shoulder shrugs, wrist
  and finger stretches, standing hip circles, calf raises, side stretch, gentle
  back twist, 2-minute walk, 4-7-8 breathing, 20-20-20 eye rest), a "Drink water"
  hint with a glass emoji, and a posture nudge every fourth alert.
- **Workday aware** - Sun-Thu by default, an optional lunch window
  (reminders inside lunch shift to the end of lunch), mid-day launches compute
  the correct next reminder, and outside working hours the app idles quietly.
- **Control panel** - next reminder, live countdown, Pause/Resume,
  meeting mode (30 or 60 minutes) and Quit. Closing the window only minimises it,
  so the timer keeps running, `Quit` asks for confirmation, and the panel
  reopens wherever you last dragged it.
- **Auditable** - every reminder and action is appended to a local CSV, and a
  daily summary (breaks taken vs total) is written at `END_TIME`.
- **Stdlib only** - no runtime dependencies at all.

## Installation

### From source (any OS)

```bash
git clone https://github.com/jubayer69-ops/Break-time.git
cd break-timer
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install .
break-timer --version
```

Python 3.10+ is required. On Linux you may need the Tk bindings
(`sudo apt install python3-tk`).

For development (editable install plus the test/lint tools):

```bash
pip install -e .
pip install -r requirements-dev.txt
```

### Windows `.exe` from Releases

1. Open the [Releases](https://github.com/jubayer69-ops/Break-time/releases) page.
2. Download `break-timer.exe` from the latest release.
3. Double-click it (or put a shortcut in your Startup folder - see below).

The released `.exe` is built with `--windowed`, so it has no console window.
Use the source install when you want CLI output such as `--version`.

## Usage

```bash
break-timer                 # start the timer with the config in your user folder
break-timer --test          # fire one alert immediately (great for checking the overlay)
break-timer --windowed      # large window instead of a full-screen overlay
```

### CLI flags

| Flag | Description |
| --- | --- |
| `--config PATH` | Use a different `config.json` (created with defaults if missing). |
| `--test` | Trigger one break alert immediately. |
| `--version` | Print the version and exit. |
| `--start HH:MM` | Override `START_TIME`. |
| `--end HH:MM` | Override `END_TIME`. |
| `--interval MIN` | Override `INTERVAL_MIN`. |
| `--break-min MIN` | Override `BREAK_MIN`. |
| `--snooze MIN` | Override `SNOOZE_MIN`. |
| `--max-snoozes N` | Override `MAX_SNOOZES`. |
| `--workdays Sun-Thu` | Override `WORKDAYS` (`Sun-Thu`, `Mon-Fri`, `Mon,Wed,Fri`, ...). |
| `--lunch 13:00-14:00` | Override the lunch window. |
| `--no-sound` | Mute the alert beep. |
| `--windowed` | Do not go full-screen (also handy on tiny screens). |
| `--minimized` | Start with the control panel minimised to the taskbar. |
| `--help` | Show the full help text. |

## Configuration

`config.json` is created with defaults the first time the app runs:

| Location | Path |
| --- | --- |
| Windows | `%APPDATA%\break-timer\config.json` |
| macOS | `~/Library/Application Support/break-timer/config.json` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/break-timer/config.json` |

The CSV log (`events.csv`) lives in the same folder.

| Setting | Default | Meaning |
| --- | --- | --- |
| `START_TIME` | `"09:30"` | Beginning of the working window. |
| `END_TIME` | `"18:00"` | End of the working window; never a reminder time. |
| `INTERVAL_MIN` | `60` | Minutes between reminders, counted from `START_TIME`. |
| `BREAK_MIN` | `5` | Length of the break countdown. |
| `SNOOZE_MIN` | `5` | Length of a snooze. |
| `MAX_SNOOZES` | `2` | How many times one reminder may be snoozed. |
| `WORKDAYS` | `"Sun-Thu"` | Active days: a range (`Sun-Thu`), a list (`Mon,Wed,Fri`) or a JSON array (`["Sun","Mon"]`). |
| `LUNCH_START` | `""` | Optional lunch window start, e.g. `"13:00"`. |
| `LUNCH_END` | `""` | Optional lunch window end, e.g. `"14:00"`. |
| `SOUND_ON` | `true` | Repeating beep during the alert. |
| `FULLSCREEN` | `true` | Full-screen overlay (per monitor) or a large window. |

Example - the office default for a 09:30-18:00 day with lunch at 13:00:

```json
{
  "START_TIME": "09:30",
  "END_TIME": "18:00",
  "INTERVAL_MIN": 60,
  "BREAK_MIN": 5,
  "SNOOZE_MIN": 5,
  "MAX_SNOOZES": 2,
  "WORKDAYS": "Sun-Thu",
  "LUNCH_START": "13:00",
  "LUNCH_END": "14:00",
  "SOUND_ON": true,
  "FULLSCREEN": true
}
```

Invalid values (for example `START_TIME` after `END_TIME`, or a lunch window
outside the working day) are reported on stderr and never crash the app.

## Auto-start on Windows

### Option 1 - Startup folder (simplest)

1. Press `Win+R`, type `shell:startup`, press Enter.
2. Create a shortcut to `break-timer.exe` (or to
   `pythonw.exe -m break_timer` for a source install) in that folder.

### Option 2 - Task Scheduler (more control)

1. Open **Task Scheduler** -> **Create Task**.
2. **General**: name it `break-timer`, choose *Run only when user is logged on*,
   tick *Run with highest privileges* if you use multiple monitors.
3. **Triggers** -> *New* -> **At log on** (and optionally *At startup*).
4. **Actions** -> *New* -> **Start a program** ->
   `C:\path\to\break-timer.exe` (or `pythonw.exe` with arguments `-m break_timer`).
5. **Conditions**: untick *Start the task only if the computer is on AC power*.
6. **Settings**: tick *If the task fails, restart every* 1 minute, 3 times.

The same idea works on macOS (Login Items) and Linux (an autostart `.desktop`
file in `~/.config/autostart`).

## Development

```bash
pip install -r requirements-dev.txt
pytest                # 34 tests, no display required
ruff check .          # lint
ruff format --check . # formatting
```

CI runs Windows and Linux on every push, and macOS on demand (*Actions* ->
*CI* -> *Run workflow*): free-tier macOS runners are often queued past
GitHub's 15 minute job timeout, and a cancelled job would otherwise paint the
badge red for reasons that have nothing to do with the code.

The scheduler is pure logic with an injectable clock, so tests never wait for
real time:

```python
from datetime import datetime
from break_timer.config import Config
from break_timer.scheduler import Scheduler

scheduler = Scheduler(Config(), clock=lambda: datetime(2024, 1, 1, 10, 45))  # Monday
assert scheduler.next_reminder() == datetime(2024, 1, 1, 11, 30)
```

### Build a Windows executable

```bash
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed \
  --name break-timer --paths src src/break_timer/__main__.py
# -> dist/break-timer.exe
```

Drop `--windowed` if you want a console window with CLI output. The
`.github/workflows/release.yml` workflow does exactly this for every `v*` tag
and attaches the `.exe` to the GitHub Release.

## Roadmap

- [ ] Optional system-tray icon (`pystray`) behind an extra
- [ ] Per-weekday schedules instead of one shared window
- [ ] Idle detection - pause reminders while you are away from the desk
- [ ] Statistics view for the CSV (weekly breaks taken vs skipped)
- [ ] Configurable overlay colours and volume
- [ ] Localisation of the overlay text

## Contributing

Issues and pull requests are welcome - please read
[CONTRIBUTING.md](CONTRIBUTING.md) and our
[Code of Conduct](CODE_OF_CONDUCT.md) first.

## License

Released under the [MIT License](LICENSE).
