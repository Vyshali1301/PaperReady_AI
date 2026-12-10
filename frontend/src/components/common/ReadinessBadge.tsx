interface ReadinessBadgeProps {
  category: string;
}

const READINESS_STYLES: Record<string, { label: string; style: string }> = {
  READY: {
    label: "READY",
    style: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  },
  READY_WITH_LIMITATIONS: {
    label: "READY WITH LIMITATIONS",
    style: "bg-[#DCE5F2] text-[#233B59] border-[#BFD0E8]",
  },
  NEEDS_REVIEW: {
    label: "NEEDS REVIEW",
    style: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  },
  NOT_READY: {
    label: "NOT READY",
    style: "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]",
  },
};

export function ReadinessBadge({ category }: ReadinessBadgeProps) {
  const key = (category || "").toUpperCase();
  const cfg = READINESS_STYLES[key] ?? {
    label: key || "UNKNOWN",
    style: "bg-[#EADFF0] text-[#4B325E] border-[#D8C5E3]",
  };

  return (
    <span
      className={`inline-flex items-center rounded border px-2.5 py-1 text-xs font-semibold tracking-wide ${cfg.style}`}
    >
      {cfg.label}
    </span>
  );
}
