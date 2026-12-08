import io
from datetime import datetime, timezone
import uuid
from typing import Any

from docx import Document

from app.models.document_analysis import DocumentAnalysis
from app.models.research_document import ResearchDocument


def build_docx_bytes(
    *,
    title: str | None = "Sample Research Paper",
    author: str | None = "A. Researcher",
    subject: str | None = "Conference Submission",
    headings: list[tuple[str, int]] | None = None,
    paragraphs: list[str] | None = None,
    table_rows: list[list[str]] | None = None,
) -> bytes:
    """Create a valid in-memory DOCX document for testing."""
    doc = Document()
    if title is not None:
        doc.core_properties.title = title
    if author is not None:
        doc.core_properties.author = author
    if subject is not None:
        doc.core_properties.subject = subject

    for heading_text, level in (headings or [("Introduction", 1)]):
        doc.add_heading(heading_text, level=level)

    for para_text in (paragraphs or ["This is a sample paragraph."]):
        doc.add_paragraph(para_text)

    if table_rows:
        num_cols = len(table_rows[0])
        table = doc.add_table(rows=len(table_rows), cols=num_cols)
        for r_idx, row in enumerate(table_rows):
            for c_idx, val in enumerate(row):
                table.cell(r_idx, c_idx).text = val

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class FakeResult:
    """Minimal SQLAlchemy Result stand-in for API route unit tests."""

    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalar_one_or_none(self) -> Any | None:
        return self._items[0] if self._items else None

    def scalar_one(self) -> Any:
        return self._items[0]

    def scalars(self) -> list[Any]:
        return self._items


class InMemoryDocumentSession:
    """In-memory DB session stub for unit-testing document & analysis API routes without SQLite."""

    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, ResearchDocument] = {}
        self.analyses: dict[uuid.UUID, DocumentAnalysis] = {}

    def add(self, obj: Any) -> None:
        now = datetime.now(timezone.utc)
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now
        obj.updated_at = now
        if isinstance(obj, ResearchDocument):
            if obj.upload_timestamp is None:
                obj.upload_timestamp = now
            self.docs[obj.id] = obj
        elif isinstance(obj, DocumentAnalysis):
            self.analyses[obj.id] = obj

    def commit(self) -> None:
        now = datetime.now(timezone.utc)
        for doc in self.docs.values():
            doc.updated_at = now
        for analysis in self.analyses.values():
            analysis.updated_at = now

    def refresh(self, _obj: Any) -> None:
        return None

    def rollback(self) -> None:
        return None

    def delete(self, obj: Any) -> None:
        if isinstance(obj, ResearchDocument):
            self.docs.pop(obj.id, None)
            for aid in [k for k, v in self.analyses.items() if v.document_id == obj.id]:
                self.analyses.pop(aid, None)
        elif isinstance(obj, DocumentAnalysis):
            self.analyses.pop(obj.id, None)

    def execute(self, statement: Any) -> FakeResult:
        sql_str = str(statement)
        if "FROM document_analyses" in sql_str:
            params = statement.compile().params
            doc_id = params.get("document_id_1")
            matches = [
                a for a in self.analyses.values()
                if (doc_id is None or a.document_id == doc_id)
            ]
            if "document_analyses.status =" in sql_str:
                status_val = params.get("status_1")
                matches = [a for a in matches if a.status == status_val]
            matches.sort(key=lambda a: a.created_at, reverse=True)
            return FakeResult(matches)

        if "count(" in sql_str.lower():
            return FakeResult([len(self.docs)])

        params = statement.compile().params
        if "WHERE research_documents.file_hash" in sql_str and params:
            target_hash = next(iter(params.values()))
            matches = [d for d in self.docs.values() if d.file_hash == target_hash]
            return FakeResult(matches)

        if "WHERE research_documents.id" in sql_str and params:
            target_id = next(iter(params.values()))
            doc = self.docs.get(target_id)
            return FakeResult([doc] if doc is not None else [])

        ordered = sorted(self.docs.values(), key=lambda d: d.created_at, reverse=True)
        return FakeResult(ordered)
