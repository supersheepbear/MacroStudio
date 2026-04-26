from __future__ import annotations

from pathlib import Path

from macro_studio.models import ScriptDocument, ScriptStep
from macro_studio.storage import ScriptRepository, sanitize_filename


def test_sanitize_filename_removes_windows_invalid_characters() -> None:
    assert sanitize_filename('脚本: 拖拽/输入?*') == "脚本__拖拽_输入_"


def test_repository_save_load_list_and_export(tmp_path: Path) -> None:
    repository = ScriptRepository(tmp_path)
    script = ScriptDocument(
        name="我的 脚本",
        description="保存与读取",
        steps=[ScriptStep.create("drag", name="拖拽步骤")],
    )

    saved_path = repository.save_script(script)
    restored = repository.load_script(saved_path)
    listed = repository.list_scripts()
    exported_path = repository.export_script(restored, tmp_path / "exports" / "demo.json")

    assert saved_path.exists()
    assert restored.name == "我的 脚本"
    assert listed[0].path == saved_path
    assert exported_path.exists()
