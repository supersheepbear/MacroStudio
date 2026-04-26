from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .models import ScriptDocument


INVALID_FILENAME_PATTERN = re.compile(r'[\\/:*?"<>|]+')


def default_storage_root() -> Path:
    """Return the default writable storage root for user scripts."""

    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / "MacroStudio"
    return Path.home() / ".macro_studio"


def sanitize_filename(name: str) -> str:
    """Convert an arbitrary script name into a Windows-safe stem."""

    cleaned = INVALID_FILENAME_PATTERN.sub("_", name).strip().strip(".")
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned or "untitled_script"


@dataclass(frozen=True)
class StoredScriptInfo:
    """Metadata about a saved script."""

    path: Path
    name: str
    modified_at: float


class ScriptRepository:
    """Persist and load user-authored scripts."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = Path(root_dir or default_storage_root())
        self.scripts_dir = self.root_dir / "scripts"
        self.scripts_dir.mkdir(parents=True, exist_ok=True)

    def suggested_path(self, script: ScriptDocument) -> Path:
        """Return the default save location for a document."""

        return self.scripts_dir / f"{sanitize_filename(script.name)}.json"

    def list_scripts(self) -> list[StoredScriptInfo]:
        """List saved scripts from newest to oldest."""

        items: list[StoredScriptInfo] = []
        for path in self.scripts_dir.glob("*.json"):
            stat = path.stat()
            items.append(StoredScriptInfo(path=path, name=path.stem, modified_at=stat.st_mtime))
        return sorted(items, key=lambda item: item.modified_at, reverse=True)

    def load_script(self, path: Path) -> ScriptDocument:
        """Load a script document from disk."""

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return ScriptDocument.from_dict(payload)

    def save_script(self, script: ScriptDocument, path: Path | None = None) -> Path:
        """Save a script document and return its path."""

        target_path = Path(path or self.suggested_path(script))
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(json.dumps(script.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return target_path

    def delete_script(self, path: Path) -> None:
        """Delete a saved script if it exists."""

        target = Path(path)
        if target.exists():
            target.unlink()

    def import_script(self, source_path: Path) -> Path:
        """Load an external script and copy it into the repository."""

        script = self.load_script(source_path)
        return self.save_script(script)

    def export_script(self, script: ScriptDocument, target_path: Path) -> Path:
        """Write a script to an arbitrary export path."""

        return self.save_script(script, path=target_path)
