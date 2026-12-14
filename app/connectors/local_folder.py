"""Reads documents from the local documents folder (LOCAL_DOCS_DIR).

Files get there by being copied in, or by being uploaded from the chat UI.
It produces exactly the same SourceFile objects as the SharePoint connector.
"""
import re
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.connectors.base import SUPPORTED_EXTENSIONS, Connector
from app.models import SourceFile


class LocalFolderConnector(Connector):
    name = "local"

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root) if root else settings.resolved_docs_dir()
        self.root.mkdir(parents=True, exist_ok=True)

    def _to_source_file(self, p: Path) -> SourceFile:
        st = p.stat()
        rel = p.relative_to(self.root).as_posix()
        return SourceFile(
            source=self.name,
            item_id=rel,
            name=p.name,
            path=rel,
            url=p.resolve().as_uri(),
            version=f"{st.st_mtime_ns}-{st.st_size}",
            modified_at=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc),
            size=st.st_size,
            acl=[],
        )

    def list_files(self) -> Iterator[SourceFile]:
        for p in sorted(self.root.rglob("*")):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS and not p.name.startswith("~$"):
                yield self._to_source_file(p)

    def read_bytes(self, f: SourceFile) -> bytes:
        return self.resolve(f.item_id).read_bytes()

    # ---------- used by the upload / delete / open endpoints ----------
    def resolve(self, rel_path: str) -> Path:
        """Absolute path of a file inside the folder; refuses anything that escapes it."""
        p = (self.root / rel_path).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("Path is outside the documents folder")
        return p

    def get_file(self, rel_path: str) -> SourceFile:
        return self._to_source_file(self.resolve(rel_path))

    def save_upload(self, filename: str, data: bytes) -> SourceFile:
        """Store an uploaded file (overwriting a file of the same name = a new version)."""
        name = safe_filename(filename)
        target = self.resolve(name)
        target.write_bytes(data)
        return self._to_source_file(target)

    def delete_file(self, rel_path: str) -> None:
        p = self.resolve(rel_path)
        if p.exists():
            p.unlink()


def safe_filename(filename: str) -> str:
    """Keep only the base name and harmless characters (blocks '../' tricks and odd names)."""
    name = Path(filename.replace("\\", "/")).name.strip()
    name = re.sub(r"[^\w.\- ()&]+", "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name or "." not in name:
        raise ValueError("Invalid file name")
    return name[:180]
