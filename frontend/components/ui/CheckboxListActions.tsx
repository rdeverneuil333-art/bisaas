"use client";

import { cn } from "@/lib/utils";

type CheckboxListActionsProps = {
  totalCount: number;
  selectedCount: number;
  onSelectAll: () => void;
  onUnselectAll: () => void;
  className?: string;
  size?: "xs" | "sm";
};

export function CheckboxListActions({
  totalCount,
  selectedCount,
  onSelectAll,
  onUnselectAll,
  className,
  size = "xs",
}: CheckboxListActionsProps) {
  if (totalCount === 0) return null;

  const allSelected = selectedCount === totalCount;
  const noneSelected = selectedCount === 0;
  const textSize = size === "xs" ? "text-xs" : "text-sm";

  return (
    <div className={cn("flex items-center gap-2", textSize, className)} role="group" aria-label="Selection actions">
      <button
        type="button"
        onClick={onSelectAll}
        disabled={allSelected}
        className="font-medium text-brand-600 transition hover:text-brand-700 disabled:cursor-default disabled:text-slate-400 dark:text-accent dark:hover:text-white dark:disabled:text-slate-500"
      >
        Select all
      </button>
      <span className="text-slate-300 dark:text-slate-600" aria-hidden>
        ·
      </span>
      <button
        type="button"
        onClick={onUnselectAll}
        disabled={noneSelected}
        className="font-medium text-brand-600 transition hover:text-brand-700 disabled:cursor-default disabled:text-slate-400 dark:text-accent dark:hover:text-white dark:disabled:text-slate-500"
      >
        Unselect all
      </button>
    </div>
  );
}

export function mergeSelections(current: string[], ids: string[]): string[] {
  return [...new Set([...current, ...ids])];
}

export function removeSelections(current: string[], ids: string[]): string[] {
  const remove = new Set(ids);
  return current.filter((id) => !remove.has(id));
}

export function countSelected(selected: string[], options: string[]): number {
  const optionSet = new Set(options);
  return selected.filter((id) => optionSet.has(id)).length;
}
