from __future__ import annotations

import threading

from macro_studio.models import ScriptDocument, ScriptStep
from macro_studio.runner import ScriptRunner


class RecordingBackend:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []

    def _record(self, name: str, *args: object, **kwargs: object) -> None:
        self.calls.append((name, args, kwargs))

    def cursor_position(self) -> tuple[int, int]:
        return (10, 20)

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


def test_runner_executes_common_mouse_and_keyboard_actions() -> None:
    backend = RecordingBackend()
    runner = ScriptRunner(backend=backend, sleep_fn=lambda _seconds: None)
    script = ScriptDocument(
        name="综合动作",
        steps=[
            ScriptStep(
                action="click",
                name="连点",
                params={"x": 100, "y": 200, "button": "left", "clicks": 3, "interval": 0.2, "move_duration": 0.0},
            ),
            ScriptStep(
                action="mouse_hold",
                name="按住鼠标",
                params={"x": 200, "y": 240, "button": "right", "hold_seconds": 0.2, "move_duration": 0.0},
            ),
            ScriptStep(action="hotkey", name="保存", params={"keys": "ctrl+shift+s", "interval": 0.1}),
            ScriptStep(action="type_text", name="输入文本", params={"text": "hello", "interval": 0.01}),
        ],
    )

    result = runner.execute(script)

    call_names = [name for name, _args, _kwargs in backend.calls]
    assert result.completed is True
    assert result.successful is True
    assert call_names == [
        "move_to",
        "click",
        "move_to",
        "mouse_down",
        "mouse_up",
        "hotkey",
        "write",
    ]


def test_runner_dry_run_skips_backend_calls() -> None:
    backend = RecordingBackend()
    runner = ScriptRunner(backend=backend, sleep_fn=lambda _seconds: None)
    script = ScriptDocument(name="预演", steps=[ScriptStep.create("move_to")])

    result = runner.execute(script, dry_run=True)

    assert result.completed is True
    assert result.successful is True
    assert backend.calls == []


def test_runner_stop_during_hold_releases_button_and_marks_stopped() -> None:
    backend = RecordingBackend()
    stop_event = threading.Event()

    def sleeper(_seconds: float) -> None:
        stop_event.set()

    runner = ScriptRunner(backend=backend, sleep_fn=sleeper)
    script = ScriptDocument(
        name="停止测试",
        steps=[
            ScriptStep(
                action="mouse_hold",
                name="按住后停止",
                params={"x": 320, "y": 240, "button": "left", "hold_seconds": 1.0, "move_duration": 0.0},
            )
        ],
    )

    result = runner.execute(script, stop_event=stop_event)

    assert result.completed is False
    assert result.stopped is True
    assert [name for name, _args, _kwargs in backend.calls] == ["move_to", "mouse_down", "mouse_up"]
