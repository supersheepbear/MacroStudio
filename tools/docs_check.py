from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOC_PATH = ROOT / "docs" / "usage.md"


def main() -> int:
    if not DOC_PATH.is_file():
        raise SystemExit(f"missing docs file: {DOC_PATH}")

    content = DOC_PATH.read_text(encoding="utf-8")
    required_snippets = [
        "uv run macro-studio",
        "uv run python app.py --check",
        "保存到脚本库",
        "模拟执行",
        "移动鼠标到坐标",
        "点击 / 连点",
        "拖拽",
        "组合键",
        "本地游戏自动化建议",
    ]

    missing = [snippet for snippet in required_snippets if snippet not in content]
    if missing:
        raise SystemExit(f"docs missing required snippets: {missing}")

    print("docs check ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
