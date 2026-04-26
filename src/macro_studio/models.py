from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from .actions import build_default_params, coerce_params, step_summary


def timestamp_now() -> str:
    """Return a compact local timestamp string."""

    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class ScriptStep:
    """Single user-authored automation step."""

    action: str
    name: str
    enabled: bool = True
    params: dict[str, Any] = field(default_factory=dict)
    step_id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        self.params = coerce_params(self.action, self.params or build_default_params(self.action))

    @property
    def summary(self) -> str:
        """Return a one-line summary for list/table views."""

        return step_summary(self.action, self.params)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the step to a plain dictionary."""

        return {
            "id": self.step_id,
            "name": self.name,
            "action": self.action,
            "enabled": self.enabled,
            "params": dict(self.params),
        }

    @classmethod
    def create(cls, action: str, *, name: str | None = None) -> "ScriptStep":
        """Create a new step from action defaults."""

        label_name = name or f"{action.replace('_', ' ').title()} Step"
        return cls(action=action, name=label_name, params=build_default_params(action))

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ScriptStep":
        """Deserialize a step from a dictionary payload."""

        return cls(
            action=str(payload.get("action", "wait")),
            name=str(payload.get("name", "Unnamed Step")),
            enabled=bool(payload.get("enabled", True)),
            params=dict(payload.get("params", {})),
            step_id=str(payload.get("id", "") or uuid4().hex),
        )


@dataclass
class ScriptDocument:
    """A full automation script."""

    name: str = "未命名脚本"
    description: str = ""
    loop_count: int = 1
    stop_on_error: bool = True
    steps: list[ScriptStep] = field(default_factory=list)
    version: int = 1
    created_at: str = field(default_factory=timestamp_now)
    updated_at: str = field(default_factory=timestamp_now)

    def touch(self) -> None:
        """Update the modification timestamp."""

        self.updated_at = timestamp_now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the document to a JSON-friendly dictionary."""

        self.touch()
        return {
            "version": self.version,
            "name": self.name,
            "description": self.description,
            "loop_count": max(1, int(self.loop_count)),
            "stop_on_error": self.stop_on_error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "steps": [step.to_dict() for step in self.steps],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ScriptDocument":
        """Deserialize a document from a dictionary payload."""

        steps = [ScriptStep.from_dict(step_payload) for step_payload in payload.get("steps", [])]
        return cls(
            version=int(payload.get("version", 1)),
            name=str(payload.get("name", "未命名脚本")),
            description=str(payload.get("description", "")),
            loop_count=max(1, int(payload.get("loop_count", 1))),
            stop_on_error=bool(payload.get("stop_on_error", True)),
            steps=steps,
            created_at=str(payload.get("created_at", timestamp_now())),
            updated_at=str(payload.get("updated_at", timestamp_now())),
        )

    def clone(self) -> "ScriptDocument":
        """Create a detached in-memory copy."""

        return ScriptDocument.from_dict(self.to_dict())
