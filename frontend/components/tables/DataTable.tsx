"use client";

import { useMemo, useState } from "react";
import { Download, ChevronUp, ChevronDown } from "lucide-react";
import { Skeleton } from "@/components/ui/Skeleton";
import { cn } from "@/lib/utils";

export type Column<T> = {
  key: keyof T | string;
  label: string;
  sortable?: boolean;
  render?: (row: T) => React.ReactNode;
};

type Props<T extends Record<string, unknown>> = {
  columns: Column<T>[];
  data: T[];
  loading?: boolean;
  onRowClick?: (row: T) => void;
  pagination?: boolean;
  searchable?: boolean;
  exportable?: boolean;
  pageSizeOptions?: number[];
};

export function DataTable<T extends Record<string, unknown>>({
  columns,
  data,
  loading,
  onRowClick,
  pagination = true,
  searchable = true,
  exportable = true,
  pageSizeOptions = [25, 50, 100],
}: Props<T>) {
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(pageSizeOptions[0]);

  const filtered = useMemo(() => {
    let rows = [...data];
    if (search) {
      const q = search.toLowerCase();
      rows = rows.filter((r) =>
        Object.values(r).some((v) => String(v).toLowerCase().includes(q))
      );
    }
    if (sortKey) {
      rows.sort((a, b) => {
        const av = a[sortKey as keyof T];
        const bv = b[sortKey as keyof T];
        if (av === bv) return 0;
        const cmp = av! > bv! ? 1 : -1;
        return sortDir === "asc" ? cmp : -cmp;
      });
    }
    return rows;
  }, [data, search, sortKey, sortDir]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const paged = pagination
    ? filtered.slice(page * pageSize, page * pageSize + pageSize)
    : filtered;

  const exportCsv = () => {
    const header = columns.map((c) => c.label).join(",");
    const lines = filtered.map((row) =>
      columns.map((c) => JSON.stringify(row[c.key as keyof T] ?? "")).join(",")
    );
    const blob = new Blob([[header, ...lines].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "export.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="space-y-2 rounded-lg border p-4">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="rounded-lg border bg-white dark:bg-slate-900">
      <div className="flex flex-wrap items-center gap-2 border-b p-3">
        {searchable && (
          <input
            type="search"
            placeholder="Search..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
            className="rounded-md border px-3 py-1.5 text-sm focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
            aria-label="Search table"
          />
        )}
        {exportable && (
          <button
            type="button"
            onClick={exportCsv}
            className="ml-auto flex items-center gap-1 rounded-md border px-3 py-1.5 text-sm hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
            aria-label="Export CSV"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-slate-50 dark:bg-slate-800">
              {columns.map((col) => (
                <th key={String(col.key)} className="px-4 py-2 text-left font-medium">
                  {col.sortable ? (
                    <button
                      type="button"
                      className="flex items-center gap-1 focus-visible:ring-2 focus-visible:ring-brand-500"
                      onClick={() => {
                        if (sortKey === col.key) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
                        else {
                          setSortKey(String(col.key));
                          setSortDir("asc");
                        }
                      }}
                      aria-label={`Sort by ${col.label}`}
                    >
                      {col.label}
                      {sortKey === col.key &&
                        (sortDir === "asc" ? (
                          <ChevronUp className="h-3 w-3" />
                        ) : (
                          <ChevronDown className="h-3 w-3" />
                        ))}
                    </button>
                  ) : (
                    col.label
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paged.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-8 text-center text-slate-500">
                  No rows match your search
                </td>
              </tr>
            ) : (
              paged.map((row, i) => (
                <tr
                  key={i}
                  className={cn(
                    "border-b hover:bg-slate-50 dark:hover:bg-slate-800/50",
                    onRowClick && "cursor-pointer focus-visible:ring-2 focus-visible:ring-brand-500"
                  )}
                  onClick={() => onRowClick?.(row)}
                  onKeyDown={(e) => {
                    if (onRowClick && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      onRowClick(row);
                    }
                  }}
                  tabIndex={onRowClick ? 0 : undefined}
                  role={onRowClick ? "button" : undefined}
                  aria-label={onRowClick ? `View row ${i + 1}` : undefined}
                >
                  {columns.map((col) => (
                    <td key={String(col.key)} className="px-4 py-2">
                      {col.render
                        ? col.render(row)
                        : String(row[col.key as keyof T] ?? "—")}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      {pagination && (
        <div className="flex items-center justify-between border-t px-4 py-2 text-sm">
          <select
            value={pageSize}
            onChange={(e) => {
              setPageSize(Number(e.target.value));
              setPage(0);
            }}
            className="rounded border px-2 py-1 focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
            aria-label="Rows per page"
          >
            {pageSizeOptions.map((n) => (
              <option key={n} value={n}>
                {n} per page
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page === 0}
              onClick={() => setPage((p) => p - 1)}
              className="rounded border px-2 py-1 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-40"
              aria-label="Previous page"
            >
              Prev
            </button>
            <span>
              Page {page + 1} of {pageCount}
            </span>
            <button
              type="button"
              disabled={page >= pageCount - 1}
              onClick={() => setPage((p) => p + 1)}
              className="rounded border px-2 py-1 focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-40"
              aria-label="Next page"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
