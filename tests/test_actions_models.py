from __future__ import annotations

from macro_studio.actions import build_default_params, parse_hotkey_keys
from macro_studio.models import ScriptDocument, ScriptStep


def test_step_create_uses_defaults_and_summary() -> None:
    step = ScriptStep.create("click", name="连续点击目标")

    assert step.params == build_default_params("click")
    assert "点击" in step.summary
    assert step.name == "连续点击目标"


def test_document_round_trip_preserves_multiline_text() -> None:
    original = ScriptDocument(
        name="表单填写",
        description="测试多行文本和重复次数",
        loop_count=3,
        stop_on_error=False,
        steps=[
            ScriptStep(
                action="type_text",
                name="输入说明",
                params={"text": "hello\nworld", "interval": 0.03},
            )
        ],
    )

    restored = ScriptDocument.from_dict(original.to_dict())

    assert restored.name == "表单填写"
    assert restored.loop_count == 3
    assert restored.stop_on_error is False
    assert restored.steps[0].params["text"] == "hello\nworld"
    assert "hello\\nworld" in restored.steps[0].summary


def test_parse_hotkey_keys_accepts_plus_and_comma_formats() -> None:
    assert parse_hotkey_keys("ctrl+shift+s") == ["ctrl", "shift", "s"]
    assert parse_hotkey_keys("ctrl, alt, delete") == ["ctrl", "alt", "delete"]
