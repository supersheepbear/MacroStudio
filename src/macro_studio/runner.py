from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .actions import coerce_params, parse_hotkey_keys
from .models import ScriptDocument, ScriptStep


class AutomationBackend(Protocol):
    """Protocol describing the automation backend used by the runner."""

    def cursor_position(self) -> tuple[int, int]: ...
    def move_to(self, x: int, y: int, duration: float = 0.0) -> None: ...
    def move_rel(self, dx: int, dy: int, duration: float = 0.0) -> None: ...
    def click(self, *, x: int, y: int, button: str, clicks: int, interval: float) -> None: ...
    def mouse_down(self, *, button: str) -> None: ...
    def mouse_up(self, *, button: str) -> None: ...
    def drag_to(self, x: int, y: int, duration: float, button: str) -> None: ...
    def scroll(self, amount: int) -> None: ...
    def hscroll(self, amount: int) -> None: ...
    def press(self, key: str, presses: int, interval: float) -> None: ...
    def key_down(self, key: str) -> None: ...
    def key_up(self, key: str) -> None: ...
    def hotkey(self, *keys: str, interval: float) -> None: ...
    def write(self, text: str, interval: float) -> None: ...


class PyAutoGuiBackend:
    """Thin adapter around pyautogui so the runner stays testable."""

    def __init__(self) -> None:
        import pyautogui

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0
        self._pyautogui = pyautogui

    def cursor_position(self) -> tuple[int, int]:
        position = self._pyautogui.position()
        return int(position.x), int(position.y)

    def move_to(self, x: int, y: int, duration: float = 0.0) -> None:
        self._pyautogui.moveTo(x=x, y=y, duration=duration)

    def move_rel(self, dx: int, dy: int, duration: float = 0.0) -> None:
        self._pyautogui.move(dx, dy, duration=duration)

    def click(self, *, x: int, y: int, button: str, clicks: int, interval: float) -> None:
        self._pyautogui.click(x=x, y=y, button=button, clicks=clicks, interval=interval)

    def mouse_down(self, *, button: str) -> None:
        self._pyautogui.mouseDown(button=button)

    def mouse_up(self, *, button: str) -> None:
        self._pyautogui.mouseUp(button=button)

    def drag_to(self, x: int, y: int, duration: float, button: str) -> None:
        self._pyautogui.dragTo(x=x, y=y, duration=duration, button=button)

    def scroll(self, amount: int) -> None:
        self._pyautogui.scroll(amount)

    def hscroll(self, amount: int) -> None:
        self._pyautogui.hscroll(amount)

    def press(self, key: str, presses: int, interval: float) -> None:
        self._pyautogui.press(key, presses=presses, interval=interval)

    def key_down(self, key: str) -> None:
        self._pyautogui.keyDown(key)

    def key_up(self, key: str) -> None:
        self._pyautogui.keyUp(key)

    def hotkey(self, *keys: str, interval: float) -> None:
        self._pyautogui.hotkey(*keys, interval=interval)

    def write(self, text: str, interval: float) -> None:
        self._pyautogui.write(text, interval=interval)


@dataclass
class RunResult:
    """Execution result metadata."""

    completed: bool
    successful: bool
    stopped: bool
    steps_executed: int
    errors: list[str] = field(default_factory=list)


class ScriptRunner:
    """Execute script documents against an automation backend."""

    def __init__(self, backend: AutomationBackend, sleep_fn: Callable[[float], None] | None = None) -> None:
        self.backend = backend
        self.sleep_fn = sleep_fn or time.sleep

    def execute(
        self,
        script: ScriptDocument,
        *,
        stop_event: threading.Event | None = None,
        log: Callable[[str], None] | None = None,
        dry_run: bool = False,
    ) -> RunResult:
        """Execute or simulate a full document."""

        stopper = stop_event or threading.Event()
        logger = log or (lambda message: None)
        errors: list[str] = []
        steps_executed = 0

        for loop_index in range(max(1, int(script.loop_count))):
            logger(f"开始第 {loop_index + 1}/{max(1, int(script.loop_count))} 轮执行")
            for step_index, step in enumerate(script.steps, start=1):
                if stopper.is_set():
                    logger("收到停止请求，执行提前结束。")
                    return RunResult(
                        completed=False,
                        successful=not errors,
                        stopped=True,
                        steps_executed=steps_executed,
                        errors=errors,
                    )
                if not step.enabled:
                    logger(f"跳过已禁用步骤 {step_index}: {step.name}")
                    continue

                logger(f"步骤 {step_index}: {step.name} -> {step.summary}")
                try:
                    self._execute_step(step, stopper=stopper, dry_run=dry_run)
                except InterruptedError:
                    logger("收到停止请求，当前步骤已安全中止。")
                    return RunResult(
                        completed=False,
                        successful=not errors,
                        stopped=True,
                        steps_executed=steps_executed,
                        errors=errors,
                    )
                except Exception as exc:
                    message = f"步骤失败 [{step.name}]: {exc}"
                    errors.append(message)
                    logger(message)
                    if script.stop_on_error:
                        logger("脚本设置为遇错即停，已终止后续步骤。")
                        return RunResult(
                            completed=False,
                            successful=False,
                            stopped=False,
                            steps_executed=steps_executed,
                            errors=errors,
                        )
                else:
                    steps_executed += 1

        logger("脚本执行结束。")
        return RunResult(
            completed=True,
            successful=not errors,
            stopped=False,
            steps_executed=steps_executed,
            errors=errors,
        )

    def _execute_step(self, step: ScriptStep, *, stopper: threading.Event, dry_run: bool) -> None:
        params = coerce_params(step.action, step.params)
        if dry_run:
            return

        if step.action == "wait":
            self._sleep_with_stop(float(params["seconds"]), stopper)
            return

        if step.action == "move_to":
            self.backend.move_to(int(params["x"]), int(params["y"]), float(params["duration"]))
            return

        if step.action == "move_by":
            self.backend.move_rel(int(params["dx"]), int(params["dy"]), float(params["duration"]))
            return

        if step.action == "click":
            self.backend.move_to(int(params["x"]), int(params["y"]), float(params["move_duration"]))
            self.backend.click(
                x=int(params["x"]),
                y=int(params["y"]),
                button=str(params["button"]),
                clicks=int(params["clicks"]),
                interval=float(params["interval"]),
            )
            return

        if step.action == "mouse_hold":
            self.backend.move_to(int(params["x"]), int(params["y"]), float(params["move_duration"]))
            self.backend.mouse_down(button=str(params["button"]))
            try:
                self._sleep_with_stop(float(params["hold_seconds"]), stopper)
            finally:
                self.backend.mouse_up(button=str(params["button"]))
            return

        if step.action == "mouse_down":
            self.backend.move_to(int(params["x"]), int(params["y"]), float(params["move_duration"]))
            self.backend.mouse_down(button=str(params["button"]))
            return

        if step.action == "mouse_up":
            self.backend.move_to(int(params["x"]), int(params["y"]), float(params["move_duration"]))
            self.backend.mouse_up(button=str(params["button"]))
            return

        if step.action == "drag":
            self.backend.move_to(int(params["from_x"]), int(params["from_y"]), float(params["move_duration"]))
            self.backend.drag_to(
                int(params["to_x"]),
                int(params["to_y"]),
                duration=float(params["duration"]),
                button=str(params["button"]),
            )
            return

        if step.action == "scroll":
            if int(params["vertical"]) != 0:
                self.backend.scroll(int(params["vertical"]))
            if int(params["horizontal"]) != 0:
                self.backend.hscroll(int(params["horizontal"]))
            return

        if step.action == "key_tap":
            self.backend.press(str(params["key"]), int(params["presses"]), float(params["interval"]))
            return

        if step.action == "key_hold":
            self.backend.key_down(str(params["key"]))
            try:
                self._sleep_with_stop(float(params["hold_seconds"]), stopper)
            finally:
                self.backend.key_up(str(params["key"]))
            return

        if step.action == "key_down":
            self.backend.key_down(str(params["key"]))
            return

        if step.action == "key_up":
            self.backend.key_up(str(params["key"]))
            return

        if step.action == "hotkey":
            keys = parse_hotkey_keys(params["keys"])
            if not keys:
                raise ValueError("组合键不能为空。")
            self.backend.hotkey(*keys, interval=float(params["interval"]))
            return

        if step.action == "type_text":
            self.backend.write(str(params["text"]), float(params["interval"]))
            return

        raise ValueError(f"Unsupported action: {step.action}")

    def _sleep_with_stop(self, seconds: float, stopper: threading.Event) -> None:
        remaining = max(0.0, float(seconds))
        while remaining > 0:
            if stopper.is_set():
                raise InterruptedError("执行在等待期间被停止。")
            chunk = min(0.05, remaining)
            self.sleep_fn(chunk)
            remaining -= chunk
