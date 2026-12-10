import type { ReactNode } from "react";

export interface DataColumn<T> {
  key: string;
  header: string;
  className?: string;
  render: (row: T) => ReactNode;
}

interface DataTableProps<T> {
  columns: DataColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  caption?: string;
}

export function DataTable<T>({ columns, rows, rowKey, caption }: DataTableProps<T>) {
  return (
    <div className="overflow-x-auto rounded-md border border-[#E4DDD3] bg-[#FCFBF8]">
      <table className="min-w-full divide-y divide-[#E4DDD3] text-left text-sm">
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead className="bg-[#F5F1EB] text-xs font-semibold uppercase tracking-wider text-[#526275]">
          <tr>
            {columns.map((col) => (
              <th key={col.key} scope="col" className={`px-4 py-3 ${col.className ?? ""}`}>
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#E4DDD3] text-[#293B50]">
          {rows.map((row) => (
            <tr key={rowKey(row)} className="hover:bg-[#F5F1EB]/50">
              {columns.map((col) => (
                <td key={col.key} className={`px-4 py-3 align-top ${col.className ?? ""}`}>
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
