# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.2] - 2026-12-23

### Added

- The control panel reopens wherever you last dragged it (remembered in
  `state.json` in the user data folder, clamped to the visible screen so it can
  never come back off-screen).
- `Quit` now asks for confirmation before stopping the timer, so an accidental
  click cannot silently end the day's reminders. The Esc-held emergency exit
  still closes instantly.

## [0.1.1] - 2026-12-23

### Changed

- Closing the control panel now minimises it instead of quitting, so a stray
  click on the window close button can no longer stop the timer. The `Quit`
  button remains the explicit exit.

### Added

- `--minimized` flag to start with the control panel minimised to the taskbar.

## [0.1.0] - 2026-01-01

### Added

- Hourly break reminders derived from `START_TIME`, `END_TIME` and
  `INTERVAL_MIN`, with an injectable clock and no GUI dependency in the logic.
- Full-screen, always-on-top overlay on every monitor with a 0.5 s red/dark-red
  blink, `BREAK TIME!` headline and a big break countdown.
- Repeating alert beep (`winsound` on Windows, terminal bell / system sound
  elsewhere) that starts and stops with the alert.
- Buttons for *I'm taking my break*, *Snooze 5 min* (max 2 per reminder) and
  *Skip this one*, plus a soft chime and "Back to work!" when the countdown ends.
- `Alt+F4` blocked; holding `Esc` for three seconds is the emergency exit.
- Rotating tips: ten light exercises, a "Drink water" hint with a glass emoji and
  a posture reminder every fourth alert.
- Workday filtering (default Sun-Thu), an optional lunch window that shifts
  reminders out of lunch, and correct next-reminder computation for mid-day
  launches.
- Control panel with next reminder, live countdown, Pause/Resume, meeting mode
  (30/60 minutes) and Quit.
- CSV activity log in the per-user data folder and a daily summary at
  `END_TIME`.
- CLI flags `--test`, `--config`, `--version` and per-setting overrides.
- GitHub Actions CI (Windows, macOS, Ubuntu x Python 3.10-3.12) and a release
  workflow that builds a Windows `.exe` with PyInstaller on every `v*` tag.

[Unreleased]: https://github.com/jubayer69-ops/Break-time/compare/v0.1.2...HEAD
[0.1.2]: https://github.com/jubayer69-ops/Break-time/releases/tag/v0.1.2
[0.1.1]: https://github.com/jubayer69-ops/Break-time/releases/tag/v0.1.1
[0.1.0]: https://github.com/jubayer69-ops/Break-time/releases/tag/v0.1.0
