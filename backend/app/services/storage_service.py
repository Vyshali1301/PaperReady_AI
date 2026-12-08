from pathlib import Path
import uuid

from fastapi import status

from app.core.config import settings
from app.core.exceptions import AppError


class StorageService:
    """Manages safe local storage of uploaded original manuscripts."""

    def __init__(self, storage_root: str | Path | None = None) -> None:
        self.root_dir = Path(storage_root or settings.STORAGE_ROOT).resolve()
        self.originals_dir = (self.root_dir / "originals").resolve()
        self.originals_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_original_path(self, stored_filename: str) -> Path:
        candidate = (self.originals_dir / stored_filename).resolve()
        if candidate.parent != self.originals_dir:
            raise AppError(
                "Invalid storage target path.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="invalid_storage_path",
            )
        return candidate

    def save_original(self, document_id: uuid.UUID, raw_bytes: bytes) -> str:
        """Persist raw DOCX bytes using a generated UUID filename and return stored_filename."""
        stored_filename = f"{document_id}.docx"
        target_path = self._resolve_original_path(stored_filename)
        target_path.write_bytes(raw_bytes)
        return stored_filename

    def read_original_bytes(self, stored_filename: str) -> bytes | None:
        """Read stored original DOCX bytes safely, or return None if unavailable."""
        target_path = self._resolve_original_path(stored_filename)
        if target_path.exists() and target_path.is_file():
            return target_path.read_bytes()
        return None

    def delete_original(self, stored_filename: str) -> None:
        """Delete a stored original file if it exists."""
        target_path = self._resolve_original_path(stored_filename)
        if target_path.exists() and target_path.is_file():
            target_path.unlink()
