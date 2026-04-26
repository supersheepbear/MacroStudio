from __future__ import annotations

import argparse

from .models import ScriptDocument
from .runner import RunResult, ScriptRunner
from .samples import build_sample_script


class CheckBackend:
    """In-memory backend for local sanity checks."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []

    def _record(self, name: str, *args: object, **kwargs: object) -> None:
        self.calls.append((name, args, kwargs))

    def cursor_position(self) -> tuple[int, int]:
        return (100, 200)

    def move_to(self, x: int, y: int, duration: float = 0.0) -> None:
        self._record("move_to", x, y, duration=duration)

    def move_rel(self, dx: int, dy: int, duration: float = 0.0) -> None:
        self._record("move_rel", dx, dy, duration=duration)

    def click(self, *, x: int, y: int, button: str, clicks: int, interval: float) -> None:
        self._record("click", x, y, button=button, clicks=clicks, interval=interval)

    def mouse_down(self, *, button: str) -> None:
        self._record("mouse_down", button=button)

    def mouse_up(self, *, button: str) -> None:
        self._record("mouse_up", button=button)

    def drag_to(self, x: int, y: int, duration: float, button: str) -> None:
        self._record("drag_to", x, y, duration=duration, button=button)

    def scroll(self, amount: int) -> None:
        self._record("scroll", amount)

    def hscroll(self, amount: int) -> None:
        self._record("hscroll", amount)

    def press(self, key: str, presses: int, interval: float) -> None:
        self._record("press", key, presses, interval=interval)

    def key_down(self, key: str) -> None:
        self._record("key_down", key)

    def key_up(self, key: str) -> None:
        self._record("key_up", key)

    def hotkey(self, *keys: str, interval: float) -> None:
        self._record("hotkey", *keys, interval=interval)

    def write(self, text: str, interval: float) -> None:
        self._record("write", text, interval=interval)


def run_check() -> int:
    """Run a local non-GUI sanity check."""

    script = build_sample_script()
    assert isinstance(script, ScriptDocument)
    payload = script.to_dict()
    restored = ScriptDocument.from_dict(payload)
    backend = CheckBackend()
    runner = ScriptRunner(backend=backend, sleep_fn=lambda _seconds: None)
    result: RunResult = runner.execute(restored, dry_run=True)
    if not result.completed or not result.successful:
        raise RuntimeError("dry-run sanity check failed")
    if not restored.steps:
        raise RuntimeError("sample script lost its steps")
    print("check ok")
    return 0


def launch_gui() -> int:
    """Import and launch the PySide6 desktop application."""

    from .ui_dialog_main import run_gui

    return run_gui()


def main() -> int:
    """CLI entrypoint for the desktop application."""

    parser = argparse.ArgumentParser(description="PySide6 Windows automation script studio.")
    parser.add_argument("--check", action="store_true", help="Run a non-GUI sanity check and exit.")
    args = parser.parse_args()
    if args.check:
        return run_check()
    return launch_gui()
