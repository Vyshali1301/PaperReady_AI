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
        self.processed_dir = (self.root_dir / "processed").resolve()
        self.originals_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_original_path(self, stored_filename: str) -> Path:
        candidate = (self.originals_dir / stored_filename).resolve()
        if candidate.parent != self.originals_dir:
            raise AppError(
                "Invalid storage target path.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="invalid_storage_path",
            )
        return candidate

    def _resolve_processed_path(self, stored_filename: str) -> Path:
        candidate = (self.processed_dir / stored_filename).resolve()
        if candidate.parent != self.processed_dir:
            raise AppError(
                "Invalid processed artifact path.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="invalid_storage_path",
            )
        return candidate

    def save_original(
        self,
        document_id: uuid.UUID,
        raw_bytes: bytes,
        file_extension: str = ".docx",
    ) -> str:
        """Persist raw manuscript bytes using a generated UUID filename and return stored_filename."""
        ext = file_extension if file_extension.startswith(".") else f".{file_extension}"
        stored_filename = f"{document_id}{ext.lower()}"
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

    def save_processed(
        self,
        artifact_id: uuid.UUID,
        raw_bytes: bytes,
        file_extension: str = ".docx",
    ) -> str:
        """Persist generated processed artifact bytes separately from originals."""
        ext = file_extension if file_extension.startswith(".") else f".{file_extension}"
        stored_filename = f"{artifact_id}{ext.lower()}"
        target_path = self._resolve_processed_path(stored_filename)
        target_path.write_bytes(raw_bytes)
        return stored_filename

    def read_processed_bytes(self, stored_filename: str) -> bytes | None:
        """Read generated processed artifact bytes safely, or return None."""
        target_path = self._resolve_processed_path(stored_filename)
        if target_path.exists() and target_path.is_file():
            return target_path.read_bytes()
        return None

    def delete_processed(self, stored_filename: str) -> None:
        """Delete a stored processed artifact file if it exists."""
        target_path = self._resolve_processed_path(stored_filename)
        if target_path.exists() and target_path.is_file():
            target_path.unlink()
