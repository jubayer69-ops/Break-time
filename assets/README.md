# assets

| File | Purpose |
| --- | --- |
| `icon.ico` | Window / executable icon (64x64, 32-bit, BMP-based ICO). Used by the PyInstaller build in `.github/workflows/release.yml`. |
| `screenshot.png` | Screenshot of the break overlay (`break-timer --test --windowed`), rendered by the README. |
| `panel.png` | Screenshot of the control panel (next reminder, countdown, Pause/Meeting/Quit). |

Replace `screenshot.png` with your own capture, or add `demo.gif` and point the
README at it. Keep the icon at 64x64 or larger (256x256 recommended before a
release) - PyInstaller also accepts a multi-size ICO.
