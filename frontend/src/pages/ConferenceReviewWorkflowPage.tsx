import { useState } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Globe,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingState } from "../components/common/LoadingState";
import { PageHeader } from "../components/common/PageHeader";
import { ReadinessBadge } from "../components/common/ReadinessBadge";
import { DocxUploadDropzone } from "../components/documents/DocxUploadDropzone";
import { analysisService, type ReferenceVerificationResponse } from "../services/analysisService";
import { annotationService } from "../services/annotationService";
import { complianceService } from "../services/complianceService";
import { conferenceService } from "../services/conferenceService";
import { documentService } from "../services/documentService";
import type { ComplianceAssessmentDetailResponse } from "../types/compliance";
import type { ConferenceAnalyzeUrlResponse, ConferenceSummaryResponse } from "../types/conference";
import type { DocumentSummaryResponse } from "../types/document";

type PipelineStepStatus = "pending" | "running" | "done" | "error";

export function ConferenceReviewWorkflowPage() {
  // Step 1: Conference URL
  const [conferenceUrl, setConferenceUrl] = useState("");
  const [conferenceName, setConferenceName] = useState("");
  const [editionYear, setEditionYear] = useState("2026");
  const [extractingConf, setExtractingConf] = useState(false);
  const [confResult, setConfResult] = useState<ConferenceAnalyzeUrlResponse | null>(null);
  const [summary, setSummary] = useState<ConferenceSummaryResponse | null>(null);
  const [confConfirmed, setConfConfirmed] = useState(false);
  const [confirming, setConfirming] = useState(false);

  // Manual fallback
  const [manualText, setManualText] = useState("");
  const [manualTemplate, setManualTemplate] = useState<File | null>(null);
  const [submittingManual, setSubmittingManual] = useState(false);

  // Step 4: Manuscript upload & pipeline
  const [uploadedDoc, setUploadedDoc] = useState<DocumentSummaryResponse | null>(null);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [pipelineRunning, setPipelineRunning] = useState(false);
  const [docAnalysisStatus, setDocAnalysisStatus] = useState<PipelineStepStatus>("pending");
  const [refVerifyStatus, setRefVerifyStatus] = useState<PipelineStepStatus>("pending");
  const [complianceStatus, setComplianceStatus] = useState<PipelineStepStatus>("pending");
  const [annotationStatus, setAnnotationStatus] = useState<PipelineStepStatus>("pending");

  const [refVerificationRes, setRefVerificationRes] = useState<ReferenceVerificationResponse | null>(null);
  const [assessmentRes, setAssessmentRes] = useState<ComplianceAssessmentDetailResponse | null>(null);
  const [workflowError, setWorkflowError] = useState<unknown>(null);

  const handleAnalyzeConference = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!conferenceUrl.trim()) return;
    setExtractingConf(true);
    setWorkflowError(null);
    setConfConfirmed(false);
    try {
      const res = await conferenceService.analyzeUrl({
        official_url: conferenceUrl.trim(),
        name: conferenceName.trim() || null,
        year: editionYear ? Number(editionYear) : null,
        edition_label: editionYear.trim() || "2026",
      });
      setConfResult(res);
      setSummary(res.summary);
    } catch (err) {
      setWorkflowError(err);
    } finally {
      setExtractingConf(false);
    }
  };

  const handleManualFallback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confResult) return;
    setSubmittingManual(true);
    setWorkflowError(null);
    try {
      const updated = await conferenceService.submitManualGuidelines(
        confResult.conference.id,
        confResult.edition.id,
        { guidelinesText: manualText, templateFile: manualTemplate },
      );
      setSummary(updated);
      setManualText("");
      setManualTemplate(null);
    } catch (err) {
      setWorkflowError(err);
    } finally {
      setSubmittingManual(false);
    }
  };

  const handleConfirmRequirements = async () => {
    if (!confResult) return;
    setConfirming(true);
    setWorkflowError(null);
    try {
      await conferenceService.confirmRequirements(confResult.conference.id, confResult.edition.id);
      setConfConfirmed(true);
    } catch (err) {
      setWorkflowError(err);
    } finally {
      setConfirming(false);
    }
  };

  const handleUploadAndRunReview = async (file: File) => {
    if (!confResult) return;
    setWorkflowError(null);
    setUploadingDoc(true);
    setDocAnalysisStatus("pending");
    setRefVerifyStatus("pending");
    setComplianceStatus("pending");
    setAnnotationStatus("pending");
    setAssessmentRes(null);
    setRefVerificationRes(null);

    try {
      const doc = await documentService.upload(file);
      setUploadedDoc(doc);
      setUploadingDoc(false);

      setPipelineRunning(true);
      // 1. Manuscript Analysis
      setDocAnalysisStatus("running");
      const analysis = await analysisService.trigger(doc.id, { verify_external_references: false });
      setDocAnalysisStatus("done");

      // 2. Reference Verification (every reference attempted online)
      setRefVerifyStatus("running");
      const refRes = await analysisService.verifyReferences(doc.id, true);
      setRefVerificationRes(refRes);
      setRefVerifyStatus("done");

      // 3. Compliance Assessment against confirmed conference + formatting standard
      setComplianceStatus("running");
      const assessment = await complianceService.createAssessment({
        document_id: doc.id,
        conference_id: confResult.conference.id,
        edition_id: confResult.edition.id,
      });
      setAssessmentRes(assessment);
      setComplianceStatus("done");

      // 4. Generate Teacher-Style Reviewed Manuscript (DOCX or PDF)
      setAnnotationStatus("running");
      await annotationService.generate(doc.id, {
        analysis_id: analysis.id,
        assessment_id: assessment.id,
      });
      setAnnotationStatus("done");
    } catch (err) {
      setWorkflowError(err);
      if (docAnalysisStatus === "running") setDocAnalysisStatus("error");
      if (refVerifyStatus === "running") setRefVerifyStatus("error");
      if (complianceStatus === "running") setComplianceStatus("error");
      if (annotationStatus === "running") setAnnotationStatus("error");
    } finally {
      setUploadingDoc(false);
      setPipelineRunning(false);
    }
  };

  const fmtStandard = summary?.formatting_standard;
  const allFormatting = summary?.formatting_rules ?? [];
  const templateRules = allFormatting.filter((r) =>
    Array.isArray(r.extraction_methods)
      ? r.extraction_methods.some((m) => String(m).includes("template"))
      : false,
  );
  const webRules = allFormatting.filter((r) => !templateRules.includes(r));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Conference-First Manuscript Review"
        subtitle="Start with your target conference URL, confirm extracted rules & formatting baseline, upload your manuscript, verify every reference online, and download a teacher-style reviewed copy."
      />

      {workflowError ? <ErrorAlert error={workflowError} title="Workflow Error" /> : null}

      {/* Step 1: Conference URL */}
      <section className="rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#293B50]">
          <Globe className="h-4 w-4 text-[#233B59]" aria-hidden="true" />
          <span>Step 1 — Which conference are you planning to submit your research paper to?</span>
        </div>
        <form onSubmit={handleAnalyzeConference} className="mt-4 grid gap-3 sm:grid-cols-12">
          <div className="sm:col-span-6">
            <label htmlFor="conf-url-input" className="block text-xs font-medium text-[#526275]">
              Official Conference Website / CFP URL
            </label>
            <input
              id="conf-url-input"
              type="url"
              required
              placeholder="https://xyz-conference.org"
              value={conferenceUrl}
              onChange={(e) => setConferenceUrl(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-4">
            <label htmlFor="conf-name-input" className="block text-xs font-medium text-[#526275]">
              Conference Name (Optional)
            </label>
            <input
              id="conf-name-input"
              type="text"
              placeholder="e.g., IEEE XYZ 2026"
              value={conferenceName}
              onChange={(e) => setConferenceName(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="conf-year-input" className="block text-xs font-medium text-[#526275]">
              Year
            </label>
            <input
              id="conf-year-input"
              type="number"
              min={1950}
              max={2100}
              value={editionYear}
              onChange={(e) => setEditionYear(e.target.value)}
              className="mt-1 w-full rounded border border-[#D6CEC2] bg-white px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-12 flex items-center gap-3">
            <button
              type="submit"
              disabled={extractingConf}
              className="inline-flex items-center gap-2 rounded bg-[#233B59] px-4 py-2 text-sm font-medium text-white hover:bg-[#1B2E46] disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${extractingConf ? "animate-spin" : ""}`} aria-hidden="true" />
              {extractingConf ? "Analyzing Conference Website..." : "Analyze Conference Requirements"}
            </button>
          </div>
        </form>
        {extractingConf ? (
          <div className="mt-4">
            <LoadingState message="Fetching official conference pages, CFP links, and downloadable templates safely..." />
          </div>
        ) : null}
      </section>

      {/* Step 2 & 3: Extracted Requirements & Confirmation */}
      {confResult && summary ? (
        <section className="space-y-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-serif text-lg font-semibold text-[#293B50]">
                Step 2 — Extracted Conference Requirements: {confResult.conference.name}
              </h2>
              <p className="text-xs text-[#526275]">
                Source: {confResult.edition.official_url} • Extraction Status:{" "}
                <span className="font-semibold text-[#293B50]">{confResult.extraction_run.status}</span>
              </p>
            </div>
            {confConfirmed ? (
              <span className="inline-flex items-center gap-1.5 rounded bg-[#DCFCE7] px-3 py-1 text-xs font-semibold text-[#166534]">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Requirements Confirmed
              </span>
            ) : null}
          </div>

          {!confResult.website_accessible ? (
            <div className="rounded border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#991B1B]">
              <p className="font-semibold">Conference website could not be accessed automatically</p>
              <p className="mt-1">{confResult.access_error}</p>
              <p className="mt-1">
                You can retry above, or paste official author guidelines / upload an official DOCX template below.
              </p>
            </div>
          ) : null}

          {fmtStandard ? (
            <div
              className={`rounded border p-4 text-xs ${
                fmtStandard.is_provisional
                  ? "border-[#FDE68A] bg-[#FEF3C7] text-[#92400E]"
                  : "border-[#BFD0E8] bg-[#EFF4FA] text-[#233B59]"
              }`}
            >
              <p className="font-semibold">
                Selected Formatting Standard: {fmtStandard.standard_label} ({fmtStandard.selection_mode})
              </p>
              <p className="mt-1">{fmtStandard.reason_message}</p>
            </div>
          ) : null}

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded border border-[#E4DDD3] bg-white p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#526275]">
                Official Web Guidelines ({webRules.length + summary.important_dates.length + summary.submission_instructions.length})
              </h3>
              <ul className="mt-2 space-y-2 text-xs text-[#293B50]">
                {[...summary.important_dates, ...webRules, ...summary.submission_instructions].length === 0 ? (
                  <li className="text-[#526275]">No verified rules extracted from web pages yet.</li>
                ) : (
                  [...summary.important_dates, ...webRules, ...summary.submission_instructions].map((r) => (
                    <li key={String(r.id)} className="border-b border-[#F3EFE8] pb-1.5">
                      <span className="font-semibold">{String(r.requirement_key)}:</span> {String(r.raw_text)}
                    </li>
                  ))
                )}
              </ul>
            </div>

            <div className="rounded border border-[#E4DDD3] bg-white p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#526275]">
                Template-Extracted & Unverified Items
              </h3>
              <ul className="mt-2 space-y-2 text-xs text-[#293B50]">
                {templateRules.map((r) => (
                  <li key={String(r.id)} className="border-b border-[#F3EFE8] pb-1.5 text-[#166534]">
                    <span className="font-semibold">[Template] {String(r.requirement_key)}:</span>{" "}
                    {String(r.raw_text)}
                  </li>
                ))}
                {summary.uncertain_or_conflicting.map((r) => (
                  <li key={String(r.id)} className="border-b border-[#F3EFE8] pb-1.5 text-[#92400E]">
                    <span className="font-semibold">[{String(r.verification_status)}] {String(r.requirement_key)}:</span>{" "}
                    {String(r.raw_text)}
                  </li>
                ))}
                {templateRules.length === 0 && summary.uncertain_or_conflicting.length === 0 ? (
                  <li className="text-[#526275]">No separate template specs or uncertain items.</li>
                ) : null}
              </ul>
            </div>
          </div>

          {/* Manual guidelines / template fallback */}
          <details className="rounded border border-[#E4DDD3] bg-white p-4 text-xs">
            <summary className="cursor-pointer font-medium text-[#233B59]">
              Provide Official Guidelines Text or DOCX Template Manually (Optional Fallback)
            </summary>
            <form onSubmit={handleManualFallback} className="mt-3 space-y-3">
              <textarea
                rows={4}
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                placeholder="Paste official author guidelines (e.g., IEEE double-column, maximum 6 pages, 10pt Times New Roman, abstract max 200 words, double-blind review)..."
                className="w-full rounded border border-[#D6CEC2] p-2.5 text-xs"
              />
              <div>
                <label htmlFor="manual-template-file" className="block text-xs font-medium text-[#526275]">
                  Official Conference DOCX Template (.docx / .dotx)
                </label>
                <input
                  id="manual-template-file"
                  type="file"
                  accept=".docx,.dotx"
                  onChange={(e) => setManualTemplate(e.target.files?.[0] ?? null)}
                  className="mt-1 text-xs"
                />
              </div>
              <button
                type="submit"
                disabled={submittingManual || (!manualText.trim() && !manualTemplate)}
                className="rounded border border-[#233B59] px-3 py-1.5 text-xs font-medium text-[#233B59] hover:bg-[#EFF4FA] disabled:opacity-50"
              >
                {submittingManual ? "Processing Manual Input..." : "Apply Manual Guidelines / Template"}
              </button>
            </form>
          </details>

          <div className="flex items-center justify-end">
            <button
              type="button"
              disabled={confirming || confConfirmed}
              onClick={handleConfirmRequirements}
              className="inline-flex items-center gap-2 rounded bg-[#1E4D3B] px-4 py-2 text-sm font-medium text-white hover:bg-[#163A2C] disabled:opacity-60"
            >
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              {confConfirmed
                ? "Confirmed — Proceed to Manuscript Upload"
                : confirming
                  ? "Confirming..."
                  : "Confirm Conference Requirements & Continue"}
            </button>
          </div>
        </section>
      ) : null}

      {/* Step 4: Upload Manuscript & Run End-to-End Review */}
      {confConfirmed && confResult ? (
        <section className="space-y-4 rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-6">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#293B50]">
            <Upload className="h-4 w-4 text-[#233B59]" aria-hidden="true" />
            <span>Step 3 — Upload Your Research Manuscript (DOCX or PDF)</span>
          </div>
          <p className="text-xs text-[#526275]">
            Your original file is preserved untouched. PaperReady AI will extract its content, run all 8 analysis modules, verify every reference online, evaluate conference + formatting compliance, and generate a red-pen annotated copy.
          </p>

          <DocxUploadDropzone
            uploading={uploadingDoc || pipelineRunning}
            onUpload={handleUploadAndRunReview}
          />

          {(uploadingDoc || pipelineRunning || uploadedDoc) ? (
            <div className="grid gap-2 sm:grid-cols-4">
              {[
                { label: "1. Manuscript Analysis", st: docAnalysisStatus, icon: FileText },
                { label: "2. Reference Verification", st: refVerifyStatus, icon: ShieldCheck },
                { label: "3. Conference Compliance", st: complianceStatus, icon: ClipboardCheck },
                { label: "4. Teacher Annotations", st: annotationStatus, icon: Sparkles },
              ].map((step) => {
                const Icon = step.icon;
                const tone =
                  step.st === "done"
                    ? "border-[#BBF7D0] bg-[#DCFCE7] text-[#166534]"
                    : step.st === "running"
                      ? "border-[#BFD0E8] bg-[#EFF4FA] text-[#233B59]"
                      : step.st === "error"
                        ? "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                        : "border-[#E4DDD3] bg-white text-[#526275]";
                return (
                  <div key={step.label} className={`rounded border p-3 text-xs font-medium ${tone}`}>
                    <div className="flex items-center gap-1.5">
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{step.label}</span>
                    </div>
                    <p className="mt-1 text-[11px] uppercase">{step.st}</p>
                  </div>
                );
              })}
            </div>
          ) : null}

          {assessmentRes && uploadedDoc ? (
            <div className="space-y-4 rounded border border-[#BBF7D0] bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-serif text-lg font-semibold text-[#293B50]">
                    Pre-Submission Review Complete
                  </h3>
                  <p className="text-xs text-[#526275]">
                    Manuscript: {uploadedDoc.original_filename}
                    {refVerificationRes
                      ? ` • References Verified: ${refVerificationRes.summary.VERIFIED}/${refVerificationRes.summary.total_references}`
                      : ""}
                  </p>
                </div>
                {assessmentRes.readiness ? (
                  <ReadinessBadge category={assessmentRes.readiness.overall_category} />
                ) : null}
              </div>

              <div className="flex flex-wrap gap-3">
                <Link
                  to={`/assessments/${assessmentRes.id}/review`}
                  className="inline-flex items-center gap-1.5 rounded bg-[#233B59] px-4 py-2 text-xs font-medium text-white hover:bg-[#1B2E46]"
                >
                  Open Teacher-Style Annotated Manuscript
                </Link>
                <Link
                  to={`/assessments/${assessmentRes.id}/report`}
                  className="inline-flex items-center gap-1.5 rounded border border-[#233B59] px-4 py-2 text-xs font-medium text-[#233B59] hover:bg-[#EFF4FA]"
                >
                  View Final Readiness Report
                </Link>
                <Link
                  to={`/papers/${uploadedDoc.id}`}
                  className="inline-flex items-center gap-1.5 rounded border border-[#D6CEC2] px-4 py-2 text-xs font-medium text-[#293B50] hover:bg-[#F3EFE8]"
                >
                  View Reference Verification Details
                </Link>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
