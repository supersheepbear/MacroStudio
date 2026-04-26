from __future__ import annotations

from .models import ScriptDocument, ScriptStep


def build_sample_script() -> ScriptDocument:
    """Return a starter script that demonstrates common actions."""

    return ScriptDocument(
        name="示例：基础鼠标键盘流程",
        description="示范等待、移动、连点、拖拽、输入文本和组合键等常用能力。修改坐标后即可保存为你自己的脚本。",
        loop_count=1,
        stop_on_error=True,
        steps=[
            ScriptStep.create("wait", name="等待界面加载"),
            ScriptStep.create("move_to", name="移动到目标位置"),
            ScriptStep.create("click", name="连续点击目标"),
            ScriptStep.create("drag", name="拖拽到目标区域"),
            ScriptStep.create("type_text", name="输入示例文本"),
            ScriptStep.create("hotkey", name="发送组合键"),
        ],
    )
