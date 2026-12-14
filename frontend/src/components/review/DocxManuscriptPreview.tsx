import { useEffect, useRef } from "react";
import { Info } from "lucide-react";
import type { DocumentContentResponse } from "../../types/document";

interface DocxManuscriptPreviewProps {
  content: DocumentContentResponse | null;
  highlightedParagraphIndex: number | null;
  highlightedExcerpt: string | null;
}

interface ExtractedParagraph {
  index: number;
  text: string;
  is_heading?: boolean;
  section?: string | null;
}

export function DocxManuscriptPreview({
  content,
  highlightedParagraphIndex,
  highlightedExcerpt,
}: DocxManuscriptPreviewProps) {
  const activeRef = useRef<HTMLDivElement | null>(null);
  const rawParagraphs = (content?.extracted_content?.paragraphs ?? []) as ExtractedParagraph[];

  useEffect(() => {
    if (highlightedParagraphIndex !== null && activeRef.current?.scrollIntoView) {
      activeRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightedParagraphIndex]);

  return (
    <div className="space-y-3">
      <div className="flex items-start gap-2 rounded-md border border-[#B8CDE0] bg-[#DCE8F2]/50 p-3 text-xs text-[#293B50]">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2B5B84]" aria-hidden="true" />
        <span>
          Extracted DOCX text preview is shown below for finding navigation. Download the{" "}
          <strong>Reviewed DOCX</strong> artifact to inspect native Microsoft Word highlights and
          margin comments.
        </span>
      </div>

      <div className="max-h-[640px] space-y-2.5 overflow-y-auto rounded-md border border-[#E4DDD3] bg-[#FCFBF8] p-5">
        {rawParagraphs.length === 0 ? (
          <p className="text-sm text-[#526275]">No extracted paragraphs available for preview.</p>
        ) : (
          rawParagraphs.map((para) => {
            const isHighlighted = highlightedParagraphIndex === para.index;
            return (
              <div
                key={para.index}
                ref={isHighlighted ? activeRef : undefined}
                data-testid={`docx-para-${para.index}`}
                className={`rounded px-3 py-2 text-sm leading-relaxed transition ${
                  isHighlighted
                    ? "border border-[#D97706] bg-[#FEF3C7]/60 text-[#293B50]"
                    : "text-[#293B50]"
                }`}
              >
                <div className="mb-0.5 flex items-center justify-between text-[10px] font-mono text-[#526275]">
                  <span>Paragraph {para.index}</span>
                  {para.section ? <span>{para.section}</span> : null}
                </div>
                <p className={para.is_heading ? "font-serif text-base font-semibold" : ""}>
                  {para.text}
                </p>
                {isHighlighted && highlightedExcerpt ? (
                  <p className="mt-1 text-xs font-medium text-[#92400E]">
                    Anchored excerpt: &ldquo;{highlightedExcerpt}&rdquo;
                  </p>
                ) : null}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
