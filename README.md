# Macro Studio Windows

Macro Studio Windows is a PySide6 desktop app for building reusable mouse and keyboard automation scripts on Windows.

It is now a standalone Python package. The app source lives in `src/macro_studio`, tests live in `tests`, and the wheel is built from the root `pyproject.toml`.

## Run

```powershell
uv run macro-studio
```

Run the non-GUI sanity check:

```powershell
uv run macro-studio --check
uv run python app.py --check
```

## Test And Docs

```powershell
make doc
make test
```

## Build Wheel

```powershell
make build
```

The wheel is written to `dist/`.

## Supported Actions

- Move mouse to an absolute coordinate
- Move mouse by a relative offset
- Click and multi-click
- Hold, press, and release mouse buttons
- Drag from one point to another
- Scroll vertically and horizontally
- Tap, hold, press, and release keyboard keys
- Send hotkeys
- Type text
- Wait between steps

Saved scripts are stored under `%LOCALAPPDATA%\MacroStudio\scripts` on Windows, with a home-directory fallback for non-standard environments.
