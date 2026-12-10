export type CapabilityLevel =
  | "Available"
  | "Partially Available"
  | "Not Yet Supported"
  | "Unknown";

interface CapabilityBadgeProps {
  level: CapabilityLevel;
}

const CAPABILITY_STYLES: Record<CapabilityLevel, string> = {
  Available: "bg-[#DCEAE5] text-[#1E4D3B] border-[#B6D4C9]",
  "Partially Available": "bg-[#DCE5F2] text-[#233B59] border-[#BFD0E8]",
  "Not Yet Supported": "bg-[#EADFF0] text-[#4B325E] border-[#D8C5E3]",
  Unknown: "bg-[#F3EFE8] text-[#526275] border-[#E4DDD3]",
};

export function CapabilityBadge({ level }: CapabilityBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${CAPABILITY_STYLES[level]}`}
    >
      {level}
    </span>
  );
}
