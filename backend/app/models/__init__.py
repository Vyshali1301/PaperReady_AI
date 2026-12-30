"""ORM models package.

All SQLAlchemy models must be imported here so Alembic's target_metadata
discovers them automatically.
"""

from app.database.base import Base
from app.models.annotation import (
    AnnotationStatus,
    ArtifactStatus,
    ArtifactType,
    FindingAnnotation,
    GeneratedArtifact,
)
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
from app.models.location_anchor import AnchorMatchMethod, DocumentLocationAnchor
from app.models.reference_verification import ReferenceVerification
from app.models.research_document import (
    ExtractionStatus,
    ProcessingStatus,
    ResearchDocument,
)

__all__ = [
    "AnalysisStatus",
    "AnchorMatchMethod",
    "AnnotationStatus",
    "ArtifactStatus",
    "ArtifactType",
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
    "DocumentLocationAnchor",
    "ExtractionRunStatus",
    "ExtractionStatus",
    "FindingAnnotation",
    "GeneratedArtifact",
    "ProcessingStatus",
    "ReadinessAssessment",
    "ReadinessCategory",
    "Recommendation",
    "ReferenceVerification",
    "ResearchDocument",
    "SourceFetchStatus",
    "VerificationStatus",
]
