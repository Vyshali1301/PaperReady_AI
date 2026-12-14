import { useEffect, useRef, useState } from "react";
import { AlertTriangle, ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import type { FindingAnnotationResponse } from "../../types/annotation";
import type { DocumentPageData } from "../../types/document";

interface PdfPageViewerProps {
  fileUrl: string;
  pages: DocumentPageData[];
  pageCount: number;
  currentPage: number;
  onPageChange: (page: number) => void;
  annotations: FindingAnnotationResponse[];
  selectedFindingId: string | null;
  onSelectAnnotation: (ann: FindingAnnotationResponse) => void;
}

const SEVERITY_OVERLAY_STYLE: Record<string, string> = {
  high: "border-[#991B1B] bg-[#FEE2E2]/45 hover:bg-[#FEE2E2]/65",
  medium: "border-[#92400E] bg-[#FEF3C7]/45 hover:bg-[#FEF3C7]/65",
  low: "border-[#2B5B84] bg-[#DCE8F2]/50 hover:bg-[#DCE8F2]/70",
  info: "border-[#2B5B84] bg-[#DCE8F2]/50 hover:bg-[#DCE8F2]/70",
};

export function PdfPageViewer({
  fileUrl,
  pages,
  pageCount,
  currentPage,
  onPageChange,
  annotations,
  selectedFindingId,
  onSelectAnnotation,
}: PdfPageViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [zoom, setZoom] = useState(1.0);
  const [canvasFailed, setCanvasFailed] = useState(false);
  const [canvasSize, setCanvasSize] = useState<{ width: number; height: number } | null>(null);

  const safeTotalPages = Math.max(pageCount || pages.length || 1, 1);
  const clampedPage = Math.min(Math.max(currentPage, 1), safeTotalPages);
  const currentPageData = pages.find((p) => p.page_number === clampedPage) ?? null;

  const pdfPointWidth = currentPageData?.width || 595;
  const pdfPointHeight = currentPageData?.height || 842;

  const pageAnnotations = annotations.filter(
    (a) =>
      a.annotation_status === "APPLIED" &&
      a.page_number === clampedPage &&
      Array.isArray(a.bbox) &&
      a.bbox.length === 4,
  );

  useEffect(() => {
    let cancelled = false;
    let renderTask: { cancel?: () => void } | null = null;

    async function renderPdfPage() {
      if (!canvasRef.current || !fileUrl) return;
      try {
        const pdfjs = await import("pdfjs-dist");
        if (!pdfjs.GlobalWorkerOptions.workerSrc) {
          pdfjs.GlobalWorkerOptions.workerSrc = new URL(
            "pdfjs-dist/build/pdf.worker.min.mjs",
            import.meta.url,
          ).toString();
        }
        const loadingTask = pdfjs.getDocument({ url: fileUrl });
        const pdfDoc = await loadingTask.promise;
        if (cancelled) {
          await loadingTask.destroy();
          return;
        }
        const page = await pdfDoc.getPage(clampedPage);
        if (cancelled) {
          await loadingTask.destroy();
          return;
        }
        const viewport = page.getViewport({ scale: zoom });
        const canvas = canvasRef.current;
        if (!canvas) return;
        const context = canvas.getContext("2d");
        if (!context) {
          setCanvasFailed(true);
          return;
        }
        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        setCanvasSize({ width: canvas.width, height: canvas.height });

        const task = page.render({ canvasContext: context, viewport, canvas });
        renderTask = task;
        await task.promise;
        if (!cancelled) {
          setCanvasFailed(false);
        }
        await loadingTask.destroy();
      } catch {
        if (!cancelled) {
          setCanvasFailed(true);
        }
      }
    }

    renderPdfPage();
    return () => {
      cancelled = true;
      if (renderTask?.cancel) {
        renderTask.cancel();
      }
    };
  }, [fileUrl, clampedPage, zoom]);

  const frameWidth = canvasSize && !canvasFailed ? canvasSize.width : Math.round(pdfPointWidth * zoom);
  const frameHeight =
    canvasSize && !canvasFailed ? canvasSize.height : Math.round(pdfPointHeight * zoom);

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#E4DDD3] bg-[#F5F1EB] px-3 py-2 text-xs">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onPageChange(Math.max(1, clampedPage - 1))}
            disabled={clampedPage <= 1}
            aria-label="Previous PDF page"
            className="inline-flex items-center gap-1 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-2 py-1 font-medium text-[#293B50] hover:bg-[#EAE4DA] disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Prev
          </button>
          <span className="px-2 font-medium text-[#293B50]" data-testid="pdf-page-indicator">
            Page {clampedPage} of {safeTotalPages}
          </span>
          <button
            type="button"
            onClick={() => onPageChange(Math.min(safeTotalPages, clampedPage + 1))}
            disabled={clampedPage >= safeTotalPages}
            aria-label="Next PDF page"
            className="inline-flex items-center gap-1 rounded border border-[#D6CEC2] bg-[#FCFBF8] px-2 py-1 font-medium text-[#293B50] hover:bg-[#EAE4DA] disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.25).toFixed(2))))}
            disabled={zoom <= 0.75}
            aria-label="Zoom out"
            className="rounded border border-[#D6CEC2] bg-[#FCFBF8] p-1 text-[#293B50] hover:bg-[#EAE4DA] disabled:opacity-40"
          >
            <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          <span className="min-w-[3rem] text-center font-mono text-[#526275]">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(1.5, Number((z + 0.25).toFixed(2))))}
            disabled={zoom >= 1.5}
            aria-label="Zoom in"
            className="rounded border border-[#D6CEC2] bg-[#FCFBF8] p-1 text-[#293B50] hover:bg-[#EAE4DA] disabled:opacity-40"
          >
            <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </div>

      {currentPageData?.is_scanned ? (
        <div className="flex items-start gap-2 rounded-md border border-[#F59E0B]/40 bg-[#FEF3C7]/60 p-3 text-xs text-[#92400E]">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Page {clampedPage} appears to be scanned or image-only. OCR is not available, so text
            highlights are unsupported on this page.
          </span>
        </div>
      ) : null}

      {/* Page canvas + exact coordinate overlay */}
      <div className="overflow-auto rounded-md border border-[#E4DDD3] bg-[#EAE4DA]/50 p-4">
        <div
          className="relative mx-auto bg-white shadow-sm"
          style={{ width: `${frameWidth}px`, height: `${frameHeight}px` }}
          data-testid="pdf-page-frame"
        >
          {!canvasFailed ? (
            <canvas ref={canvasRef} className="block h-full w-full" />
          ) : (
            <div className="h-full w-full overflow-hidden p-4 text-xs text-[#293B50]">
              <p className="mb-2 border-b border-[#E4DDD3] pb-1 text-[11px] text-[#526275]">
                Extracted text layout preview (PDF canvas fallback)
              </p>
              <div className="space-y-2">
                {(currentPageData?.blocks ?? []).map((blk) => (
                  <p key={blk.block_index} className="leading-relaxed">
                    {blk.text}
                  </p>
                ))}
                {!currentPageData?.blocks?.length ? (
                  <p className="italic text-[#526275]">No extractable text blocks on this page.</p>
                ) : null}
              </div>
            </div>
          )}

          {/* Genuine coordinate annotation overlays */}
          <div className="pointer-events-none absolute inset-0" aria-label="PDF annotation overlays">
            {pageAnnotations.map((ann) => {
              const [x0, y0, x1, y1] = ann.bbox as number[];
              const leftPct = (x0 / pdfPointWidth) * 100;
              const topPct = (y0 / pdfPointHeight) * 100;
              const widthPct = Math.max(((x1 - x0) / pdfPointWidth) * 100, 1);
              const heightPct = Math.max(((y1 - y0) / pdfPointHeight) * 100, 1);
              const isSelected = selectedFindingId === ann.finding_id;
              const styleCls =
                SEVERITY_OVERLAY_STYLE[ann.severity.toLowerCase()] ?? SEVERITY_OVERLAY_STYLE.info;

              return (
                <button
                  key={ann.id}
                  type="button"
                  onClick={() => onSelectAnnotation(ann)}
                  title={`${ann.finding_id}: ${ann.exact_excerpt ?? ""}`}
                  aria-label={`Highlight for ${ann.finding_id}`}
                  data-testid={`pdf-overlay-${ann.finding_id}`}
                  className={`pointer-events-auto absolute rounded-sm border transition ${styleCls} ${
                    isSelected ? "ring-2 ring-[#293B50] ring-offset-1" : ""
                  }`}
                  style={{
                    left: `${leftPct}%`,
                    top: `${topPct}%`,
                    width: `${widthPct}%`,
                    height: `${heightPct}%`,
                  }}
                />
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
