interface StatusBadgeProps {
  status: string;
}

const STATUS_STYLES: Record<string, string> = {
  PASS: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  VERIFIED: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  COMPLETED: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  EXTRACTED: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  ISSUE: "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]",
  FAILED: "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]",
  EXPIRED: "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]",
  WARNING: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  CONFLICTING: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  UNCERTAIN: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  PARTIAL: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  PROCESSING: "bg-[#DCE5F2] text-[#233B59] border-[#BFD0E8]",
  UPLOADED: "bg-[#DCE5F2] text-[#233B59] border-[#BFD0E8]",
  PENDING: "bg-[#DCE5F2] text-[#233B59] border-[#BFD0E8]",
  UNKNOWN: "bg-[#EADFF0] text-[#4B325E] border-[#D8C5E3]",
  NOT_APPLICABLE: "bg-[#F3EFE8] text-[#526275] border-[#E4DDD3]",
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const normalized = (status || "UNKNOWN").toUpperCase();
  const style =
    STATUS_STYLES[normalized] ?? "bg-[#F3EFE8] text-[#526275] border-[#E4DDD3]";

  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium tracking-wide ${style}`}
    >
      {normalized}
    </span>
  );
}
