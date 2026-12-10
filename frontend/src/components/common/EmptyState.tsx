import type { ReactNode } from "react";

interface EmptyStateProps {
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="rounded-md border border-dashed border-[#D6CEC2] bg-[#FCFBF8] px-6 py-10 text-center">
      <h3 className="font-serif text-base font-semibold text-[#293B50]">{title}</h3>
      <p className="mx-auto mt-1.5 max-w-md text-sm text-[#526275]">{description}</p>
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  );
}
