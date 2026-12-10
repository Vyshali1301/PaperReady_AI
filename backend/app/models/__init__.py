"""ORM models package.

All SQLAlchemy models must be imported here so Alembic's target_metadata
discovers them automatically.
"""

from app.database.base import Base
from app.models.compliance import (
    AssessmentEvidence,
    AssessmentRunStatus,
    ComplianceAssessment,
    ComplianceFinding,
    ComplianceStatus,
    ReadinessAssessment,
    ReadinessCategory,
    Recommendation,
)
from app.models.conference import (
    Conference,
    ConferenceEdition,
    ConferenceEvidence,
    ConferenceExtractionRun,
    ConferenceRequirement,
    ConferenceSource,
    ExtractionRunStatus,
    SourceFetchStatus,
    VerificationStatus,
)
from app.models.document_analysis import AnalysisStatus, DocumentAnalysis
from app.models.research_document import (
    ExtractionStatus,
    ProcessingStatus,
    ResearchDocument,
)

__all__ = [
    "AnalysisStatus",
    "AssessmentEvidence",
    "AssessmentRunStatus",
    "Base",
    "ComplianceAssessment",
    "ComplianceFinding",
    "ComplianceStatus",
    "Conference",
    "ConferenceEdition",
    "ConferenceEvidence",
    "ConferenceExtractionRun",
    "ConferenceRequirement",
    "ConferenceSource",
    "DocumentAnalysis",
    "ExtractionRunStatus",
    "ExtractionStatus",
    "ProcessingStatus",
    "ReadinessAssessment",
    "ReadinessCategory",
    "Recommendation",
    "ResearchDocument",
    "SourceFetchStatus",
    "VerificationStatus",
]
