from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any


BUTTON_CHOICES = ("left", "middle", "right")


@dataclass(frozen=True)
class ActionField:
    """Describe a single editable field for an action."""

    name: str
    label: str
    kind: str
    default: Any
    help_text: str = ""
    choices: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    decimals: int = 2
    placeholder: str = ""


@dataclass(frozen=True)
class ActionDefinition:
    """Describe a supported automation action."""

    key: str
    label: str
    category: str
    description: str
    fields: tuple[ActionField, ...]


ACTION_DEFINITIONS: tuple[ActionDefinition, ...] = (
    ActionDefinition(
        key="wait",
        label="等待",
        category="流程控制",
        description="暂停一段时间，适合等待窗口加载或节奏控制。",
        fields=(
            ActionField(
                name="seconds",
                label="秒数",
                kind="float",
                default=1.0,
                minimum=0.0,
                maximum=3600.0,
                help_text="支持小数，例如 0.35 秒。",
            ),
        ),
    ),
    ActionDefinition(
        key="move_to",
        label="移动鼠标到坐标",
        category="鼠标",
        description="将鼠标移动到一个绝对屏幕坐标。",
        fields=(
            ActionField("x", "X", "int", 400, minimum=-20000, maximum=20000),
            ActionField("y", "Y", "int", 300, minimum=-20000, maximum=20000),
            ActionField("duration", "移动时长(秒)", "float", 0.2, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="move_by",
        label="相对移动鼠标",
        category="鼠标",
        description="基于当前位置做相对位移。",
        fields=(
            ActionField("dx", "水平偏移", "int", 120, minimum=-20000, maximum=20000),
            ActionField("dy", "垂直偏移", "int", 0, minimum=-20000, maximum=20000),
            ActionField("duration", "移动时长(秒)", "float", 0.2, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="click",
        label="点击 / 连点",
        category="鼠标",
        description="移动到坐标后执行单击、双击或多次点击。",
        fields=(
            ActionField("x", "X", "int", 400, minimum=-20000, maximum=20000),
            ActionField("y", "Y", "int", 300, minimum=-20000, maximum=20000),
            ActionField("button", "按键", "choice", "left", choices=BUTTON_CHOICES),
            ActionField("clicks", "点击次数", "int", 1, minimum=1, maximum=1000),
            ActionField("interval", "点击间隔(秒)", "float", 0.12, minimum=0.0, maximum=60.0),
            ActionField("move_duration", "移动时长(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="mouse_hold",
        label="按住鼠标",
        category="鼠标",
        description="移动到坐标后按住鼠标一段时间，再自动松开。",
        fields=(
            ActionField("x", "X", "int", 400, minimum=-20000, maximum=20000),
            ActionField("y", "Y", "int", 300, minimum=-20000, maximum=20000),
            ActionField("button", "按键", "choice", "left", choices=BUTTON_CHOICES),
            ActionField("hold_seconds", "按住时长(秒)", "float", 1.0, minimum=0.0, maximum=3600.0),
            ActionField("move_duration", "移动时长(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="mouse_down",
        label="按下鼠标",
        category="鼠标",
        description="高级动作：移动后按下鼠标但不松开。",
        fields=(
            ActionField("x", "X", "int", 400, minimum=-20000, maximum=20000),
            ActionField("y", "Y", "int", 300, minimum=-20000, maximum=20000),
            ActionField("button", "按键", "choice", "left", choices=BUTTON_CHOICES),
            ActionField("move_duration", "移动时长(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="mouse_up",
        label="松开鼠标",
        category="鼠标",
        description="高级动作：移动后松开鼠标。",
        fields=(
            ActionField("x", "X", "int", 400, minimum=-20000, maximum=20000),
            ActionField("y", "Y", "int", 300, minimum=-20000, maximum=20000),
            ActionField("button", "按键", "choice", "left", choices=BUTTON_CHOICES),
            ActionField("move_duration", "移动时长(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="drag",
        label="拖拽",
        category="鼠标",
        description="从起点移动到终点，按指定时长拖拽。",
        fields=(
            ActionField("from_x", "起点 X", "int", 320, minimum=-20000, maximum=20000),
            ActionField("from_y", "起点 Y", "int", 240, minimum=-20000, maximum=20000),
            ActionField("to_x", "终点 X", "int", 720, minimum=-20000, maximum=20000),
            ActionField("to_y", "终点 Y", "int", 540, minimum=-20000, maximum=20000),
            ActionField("button", "按键", "choice", "left", choices=BUTTON_CHOICES),
            ActionField("duration", "拖拽时长(秒)", "float", 0.4, minimum=0.0, maximum=60.0),
            ActionField("move_duration", "到起点时长(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="scroll",
        label="滚轮滚动",
        category="鼠标",
        description="执行垂直和水平滚动，适合翻页和表格横向滚动。",
        fields=(
            ActionField("vertical", "垂直滚动量", "int", -600, minimum=-100000, maximum=100000),
            ActionField("horizontal", "水平滚动量", "int", 0, minimum=-100000, maximum=100000),
        ),
    ),
    ActionDefinition(
        key="key_tap",
        label="按键点击",
        category="键盘",
        description="按一个键，可重复多次。",
        fields=(
            ActionField("key", "键名", "str", "enter", placeholder="例如 enter、f5、space"),
            ActionField("presses", "次数", "int", 1, minimum=1, maximum=1000),
            ActionField("interval", "间隔(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="key_hold",
        label="按住键盘按键",
        category="键盘",
        description="按下一个键并保持一段时间，再自动松开。",
        fields=(
            ActionField("key", "键名", "str", "space", placeholder="例如 shift、space"),
            ActionField("hold_seconds", "按住时长(秒)", "float", 1.0, minimum=0.0, maximum=3600.0),
        ),
    ),
    ActionDefinition(
        key="key_down",
        label="按下键盘按键",
        category="键盘",
        description="高级动作：只按下一个键，不自动松开。",
        fields=(
            ActionField("key", "键名", "str", "shift", placeholder="例如 ctrl、shift"),
        ),
    ),
    ActionDefinition(
        key="key_up",
        label="松开键盘按键",
        category="键盘",
        description="高级动作：只松开一个键。",
        fields=(
            ActionField("key", "键名", "str", "shift", placeholder="例如 ctrl、shift"),
        ),
    ),
    ActionDefinition(
        key="hotkey",
        label="组合键",
        category="键盘",
        description="一次发送多个组合键，比如 Ctrl+Shift+S。",
        fields=(
            ActionField(
                "keys",
                "按键序列",
                "str",
                "ctrl,shift,s",
                placeholder="用逗号或加号分隔，例如 ctrl+alt+t",
            ),
            ActionField("interval", "组合键间隔(秒)", "float", 0.1, minimum=0.0, maximum=60.0),
        ),
    ),
    ActionDefinition(
        key="type_text",
        label="输入文本",
        category="键盘",
        description="逐字输入一段文本，适合搜索框和表单。",
        fields=(
            ActionField("text", "文本内容", "multiline", "hello world"),
            ActionField("interval", "打字间隔(秒)", "float", 0.02, minimum=0.0, maximum=60.0),
        ),
    ),
)

ACTION_MAP = {definition.key: definition for definition in ACTION_DEFINITIONS}


def get_action_definition(action_key: str) -> ActionDefinition:
    """Return the action definition for a key."""

    try:
        return ACTION_MAP[action_key]
    except KeyError as exc:
        raise ValueError(f"Unsupported action: {action_key}") from exc


def build_default_params(action_key: str) -> dict[str, Any]:
    """Build a deep-copied default parameter dictionary."""

    definition = get_action_definition(action_key)
    return {field.name: deepcopy(field.default) for field in definition.fields}


def parse_bool(value: Any) -> bool:
    """Parse a value into a boolean."""

    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "on"}


def coerce_field_value(field: ActionField, value: Any) -> Any:
    """Coerce a value using the field metadata."""

    if value is None:
        return deepcopy(field.default)

    if field.kind == "int":
        coerced = int(value)
        if field.minimum is not None:
            coerced = max(int(field.minimum), coerced)
        if field.maximum is not None:
            coerced = min(int(field.maximum), coerced)
        return coerced

    if field.kind == "float":
        coerced = float(value)
        if field.minimum is not None:
            coerced = max(float(field.minimum), coerced)
        if field.maximum is not None:
            coerced = min(float(field.maximum), coerced)
        return coerced

    if field.kind == "bool":
        return parse_bool(value)

    text = str(value)
    if field.kind == "choice":
        if text not in field.choices:
            return deepcopy(field.default)
        return text

    return text


def coerce_params(action_key: str, params: dict[str, Any] | None) -> dict[str, Any]:
    """Coerce arbitrary parameter dictionaries into typed action params."""

    source = params or {}
    definition = get_action_definition(action_key)
    return {field.name: coerce_field_value(field, source.get(field.name, field.default)) for field in definition.fields}


def parse_hotkey_keys(raw_value: Any) -> list[str]:
    """Convert a textual hotkey representation into a clean key list."""

    if isinstance(raw_value, (list, tuple)):
        keys = [str(value).strip() for value in raw_value]
    else:
        keys = str(raw_value).replace("+", ",").split(",")
    return [key for key in (value.strip() for value in keys) if key]


def step_summary(action_key: str, params: dict[str, Any] | None = None) -> str:
    """Return a concise human-readable summary of a step."""

    clean = coerce_params(action_key, params)

    if action_key == "wait":
        return f"等待 {clean['seconds']:.2f} 秒"
    if action_key == "move_to":
        return f"移动到 ({clean['x']}, {clean['y']})，耗时 {clean['duration']:.2f} 秒"
    if action_key == "move_by":
        return f"相对移动 ({clean['dx']}, {clean['dy']})，耗时 {clean['duration']:.2f} 秒"
    if action_key == "click":
        return (
            f"在 ({clean['x']}, {clean['y']}) 用 {clean['button']} 键点击 {clean['clicks']} 次，"
            f"间隔 {clean['interval']:.2f} 秒"
        )
    if action_key == "mouse_hold":
        return f"在 ({clean['x']}, {clean['y']}) 按住 {clean['button']} 键 {clean['hold_seconds']:.2f} 秒"
    if action_key == "mouse_down":
        return f"在 ({clean['x']}, {clean['y']}) 按下 {clean['button']} 键"
    if action_key == "mouse_up":
        return f"在 ({clean['x']}, {clean['y']}) 松开 {clean['button']} 键"
    if action_key == "drag":
        return (
            f"从 ({clean['from_x']}, {clean['from_y']}) 拖到 ({clean['to_x']}, {clean['to_y']})，"
            f"耗时 {clean['duration']:.2f} 秒"
        )
    if action_key == "scroll":
        return f"滚动：垂直 {clean['vertical']}，水平 {clean['horizontal']}"
    if action_key == "key_tap":
        return f"按键 {clean['key']} 共 {clean['presses']} 次，间隔 {clean['interval']:.2f} 秒"
    if action_key == "key_hold":
        return f"按住按键 {clean['key']} {clean['hold_seconds']:.2f} 秒"
    if action_key == "key_down":
        return f"按下按键 {clean['key']}"
    if action_key == "key_up":
        return f"松开按键 {clean['key']}"
    if action_key == "hotkey":
        return f"发送组合键 {' + '.join(parse_hotkey_keys(clean['keys']))}"
    if action_key == "type_text":
        sample = clean["text"].replace("\n", "\\n")
        if len(sample) > 18:
            sample = f"{sample[:18]}..."
        return f"输入文本 “{sample}”"

    return action_key
