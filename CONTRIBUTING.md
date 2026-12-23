# Contributing to break-timer

Thanks for taking the time to improve `break-timer`! This project is small on
purpose: standard library only, one clear job per module.

## Getting set up

```bash
git clone https://github.com/jubayer69-ops/Break-time.git
cd break-timer
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e .
pip install -r requirements-dev.txt
```

## Before you open a pull request

```bash
pytest                # must be green
ruff check .          # must be clean
ruff format .         # keep the formatting canonical
```

Then, if you touched the overlay or the control panel:

```bash
break-timer --test --windowed   # sanity-check the alert by hand
```

## Ground rules

- **Standard library only.** Runtime code must not import third-party packages.
  `pytest`, `ruff` and `pyinstaller` are development dependencies.
- **Keep the scheduler pure.** `src/break_timer/scheduler.py` must stay free of
  Tkinter and of `datetime.now()`; take the clock as an argument so tests remain
  deterministic. New scheduling behaviour needs a test in
  `tests/test_scheduler.py`.
- **Never block the Tk main loop.** Use `after()` for timers; anything
  long-running belongs in a daemon thread (see `sound.py`).
- **Fail gracefully.** Sound, tray window and multi-monitor enumeration must all
  degrade instead of raising.
- **Type hints and docstrings** on public functions and classes. Match the
  existing style (PEP 8, 100 columns, double quotes).
- One logical change per pull request, with a short, imperative title
  ("Shift lunch reminders to lunch end").

## Reporting bugs

Open an issue using the bug report template and include:

- your OS and Python version,
- the contents of `config.json` (remove anything personal),
- the last lines of `events.csv` around the problem,
- what you expected and what happened.

## Adding a new exercise tip

Add a `Tip(...)` entry to `EXERCISES` in `src/break_timer/tips.py`. Suggestions
must be light, stress-free and possible next to a desk.

## Licence

By contributing you agree that your work is released under the MIT Licence.
