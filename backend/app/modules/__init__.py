"""Analysis modules package for PaperReady AI.

Each subpackage represents an isolated domain module in the modular monolith.
In Phase 1, modules define their package boundaries and metadata only;
analysis logic will be implemented in Phases 2 through 5.
"""

from typing import Dict, List

PLANNED_MODULES: List[Dict[str, str]] = [
    {
        "id": "document_formatting",
        "name": "Document and Formatting Analysis",
        "package": "app.modules.document / app.modules.formatting",
        "status": "in_progress",
        "description": "DOCX parsing, margins, fonts, spacing, page count, and anonymization checks.",
    },
    {
        "id": "figures_tables",
        "name": "Figure and Table Cross-reference Analysis",
        "package": "app.modules.figures_tables",
        "status": "implemented",
        "description": "Figure/table numbering continuity, captions, and in-text callout verification.",
    },
    {
        "id": "citations",
        "name": "Citation and Reference Verification",
        "package": "app.modules.citations",
        "status": "implemented",
        "description": "In-text citation to bibliography mapping and reference formatting checks.",
    },
    {
        "id": "structure",
        "name": "Paper Structure Analysis",
        "package": "app.modules.structure",
        "status": "implemented",
        "description": "Detection and logical ordering of standard academic sections.",
    },
    {
        "id": "ai_writing",
        "name": "AI-Writing Risk Analysis",
        "package": "app.modules.ai_writing",
        "status": "implemented",
        "description": "Transparent linguistic risk indicators without fabricated certainty claims.",
    },
    {
        "id": "image_analysis",
        "name": "Figure and Image Intelligence",
        "package": "app.modules.image_analysis",
        "status": "planned",
        "description": "Embedded image DPI, resolution, legibility, and caption alignment.",
    },
    {
        "id": "conference",
        "name": "Conference Requirement Intelligence",
        "package": "app.modules.conference",
        "status": "implemented",
        "description": "Extraction of verifiable submission rules from official CFP/guidelines URLs.",
    },
    {
        "id": "recommendations",
        "name": "Publication Readiness and Recommendation Engine",
        "package": "app.modules.compliance / app.modules.recommendations",
        "status": "implemented",
        "description": "Evidence-based compliance comparison and prioritized improvement guidance.",
    },
]
