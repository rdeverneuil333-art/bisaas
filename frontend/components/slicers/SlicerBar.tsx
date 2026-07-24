"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDown, Search, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { CheckboxListActions } from "@/components/ui/CheckboxListActions";

export type SlicerConfig = {
  key: string;
  label: string;
  type: "multi-select" | "single-select" | "date-range" | "text-search";
  options?: { value: string; label: string }[];
  loading?: boolean;
  placeholder?: string;
  icon?: React.ReactNode;
};

export type SlicerValues = Record<string, string[]>;

export type SlicerBarProps = {
  slicers: SlicerConfig[];
  values: SlicerValues;
  onChange: (key: string, value: string[]) => void;
  onClear: () => void;
  className?: string;
};

function optionLabel(options: { value: string; label: string }[] | undefined, value: string): string {
  return options?.find((o) => o.value === value)?.label ?? value;
}

function summarizeValues(
  config: SlicerConfig,
  selected: string[]
): string {
  if (selected.length === 0) return "";
  if (config.type === "date-range") {
    const [from, to] = selected;
    if (from && to) return `${from} to ${to}`;
    if (from) return `from ${from}`;
    if (to) return `to ${to}`;
    return "";
  }
  if (config.type === "text-search") {
    return selected[0] ?? "";
  }
  if (selected.length === 1) {
    return optionLabel(config.options, selected[0]);
  }
  if (selected.length === 2) {
    return `${optionLabel(config.options, selected[0])}, ${optionLabel(config.options, selected[1])}`;
  }
  return `${selected.length} selected`;
}

function SlicerDropdown({
  config,
  selected,
  onChange,
  onClose,
  triggerRef,
}: {
  config: SlicerConfig;
  selected: string[];
  onChange: (value: string[]) => void;
  onClose: () => void;
  triggerRef: React.RefObject<HTMLButtonElement | null>;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const [search, setSearch] = useState("");
  const listId = useId();

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      const target = e.target as Node;
      if (panelRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      onClose();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose, triggerRef]);

  const filteredOptions = useMemo(() => {
    const opts = config.options ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return opts;
    return opts.filter((o) => o.label.toLowerCase().includes(q) || o.value.toLowerCase().includes(q));
  }, [config.options, search]);

  const toggleOption = (value: string) => {
    if (config.type === "single-select") {
      onChange([value]);
      onClose();
      return;
    }
    if (selected.includes(value)) {
      onChange(selected.filter((v) => v !== value));
    } else {
      onChange([...selected, value]);
    }
  };

  const selectAll = () => {
    onChange((config.options ?? []).map((o) => o.value));
  };

  const clearList = () => onChange([]);

  if (config.type === "date-range") {
    const from = selected[0] ?? "";
    const to = selected[1] ?? "";
    return (
      <div
        ref={panelRef}
        role="dialog"
        aria-label={`${config.label} options`}
        className="absolute left-0 top-full z-[60] mt-1 min-w-[280px] rounded-lg border border-gray-200 bg-white shadow-lg dark:border-gray-700 dark:bg-gray-800"
      >
        <div className="flex gap-2 p-3">
          <label className="flex flex-1 flex-col gap-1 text-xs text-gray-500">
            From
            <input
              type="date"
              value={from}
              onChange={(e) => onChange([e.target.value, to])}
              className="input-field py-1.5 text-sm"
            />
          </label>
          <label className="flex flex-1 flex-col gap-1 text-xs text-gray-500">
            To
            <input
              type="date"
              value={to}
              onChange={(e) => onChange([from, e.target.value])}
              className="input-field py-1.5 text-sm"
            />
          </label>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-label={`${config.label} options`}
      className="absolute left-0 top-full z-[60] mt-1 min-w-[220px] max-w-[320px] overflow-hidden rounded-lg border border-gray-200 bg-white shadow-lg dark:border-gray-700 dark:bg-gray-800"
    >
      <div className="border-b border-gray-200 px-3 py-2 dark:border-gray-700">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-gray-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search…"
            className="w-full rounded-md border border-gray-200 py-1.5 pl-7 pr-2 text-sm dark:border-gray-600 dark:bg-gray-900"
          />
        </div>
        {config.type === "multi-select" && (
          <CheckboxListActions
            className="mt-2"
            totalCount={config.options?.length ?? 0}
            selectedCount={selected.length}
            onSelectAll={selectAll}
            onUnselectAll={clearList}
          />
        )}
      </div>
      <div className="max-h-[260px] overflow-y-auto" id={listId}>
        {config.loading ? (
          <div className="space-y-2 p-3">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : filteredOptions.length === 0 ? (
          <div className="p-3">
            <EmptyState title="No options available" description="" />
          </div>
        ) : (
          filteredOptions.map((option) => {
            const checked = selected.includes(option.value);
            const inputId = `${listId}-${option.value}`;
            return (
              <label
                key={option.value}
                htmlFor={inputId}
                className="flex cursor-pointer items-center gap-2 px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-gray-700/60"
              >
                <input
                  id={inputId}
                  type={config.type === "single-select" ? "radio" : "checkbox"}
                  name={config.type === "single-select" ? config.key : undefined}
                  checked={checked}
                  onChange={() => toggleOption(option.value)}
                  className="accent-blue-600"
                />
                <span className="truncate text-gray-700 dark:text-gray-200">{option.label}</span>
              </label>
            );
          })
        )}
      </div>
    </div>
  );
}

function SlicerControl({
  config,
  selected,
  onChange,
  onClearOne,
}: {
  config: SlicerConfig;
  selected: string[];
  onChange: (value: string[]) => void;
  onClearOne: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [draftSearch, setDraftSearch] = useState(selected[0] ?? "");
  const triggerRef = useRef<HTMLButtonElement>(null);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const isActive = selected.length > 0;
  const summary = summarizeValues(config, selected);

  useEffect(() => {
    setDraftSearch(selected[0] ?? "");
  }, [selected]);

  useEffect(() => {
    if (config.type !== "text-search") return;
    const timer = window.setTimeout(() => {
      const next = draftSearch.trim();
      if (next === (selected[0] ?? "")) return;
      onChangeRef.current(next ? [next] : []);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [config.type, draftSearch, selected]);

  const close = useCallback(() => {
    setOpen(false);
    triggerRef.current?.focus();
  }, []);

  if (config.type === "text-search") {
    return (
      <div className="relative flex min-w-[180px] items-center">
        {config.icon ? (
          <span className="pointer-events-none absolute left-2.5 text-gray-400">{config.icon}</span>
        ) : null}
        <input
          type="search"
          aria-label={`${config.label} filter`}
          placeholder={config.placeholder ?? config.label}
          value={draftSearch}
          onChange={(e) => setDraftSearch(e.target.value)}
          className={cn(
            "rounded-md border border-gray-300 py-1.5 text-sm text-gray-700 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-300",
            config.icon ? "pl-8 pr-3" : "px-3"
          )}
        />
      </div>
    );
  }

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-label={`${config.label} filter`}
        aria-pressed={isActive}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setOpen((v) => !v);
          }
        }}
        className={cn(
          "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm",
          isActive
            ? "border border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-700 dark:bg-blue-950 dark:text-blue-300"
            : "border border-gray-300 text-gray-600 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-300 dark:hover:bg-gray-800"
        )}
      >
        {config.icon ? (
          <span className={cn("shrink-0", isActive ? "text-blue-600 dark:text-blue-400" : "text-gray-400")}>
            {config.icon}
          </span>
        ) : null}
        <span className="max-w-[200px] truncate">
          {isActive ? `${config.label}: ${summary}` : config.label}
        </span>
        {isActive ? (
          <span
            role="button"
            tabIndex={0}
            aria-label={`Clear ${config.label} filter`}
            className="ml-0.5 text-blue-400 hover:text-blue-600"
            onClick={(e) => {
              e.stopPropagation();
              onClearOne();
              setOpen(false);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                e.stopPropagation();
                onClearOne();
                setOpen(false);
              }
            }}
          >
            <X className="h-3.5 w-3.5" />
          </span>
        ) : (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-gray-400" />
        )}
      </button>
      {open ? (
        <SlicerDropdown
          config={config}
          selected={selected}
          onChange={onChange}
          onClose={close}
          triggerRef={triggerRef}
        />
      ) : null}
    </div>
  );
}

export function SlicerBar({ slicers, values, onChange, onClear, className }: SlicerBarProps) {
  const activeSummaries = useMemo(() => {
    return slicers
      .map((s) => {
        const selected = values[s.key] ?? [];
        if (!selected.length) return null;
        const summary = summarizeValues(s, selected);
        if (!summary) return null;
        return { key: s.key, label: s.label, summary };
      })
      .filter(Boolean) as { key: string; label: string; summary: string }[];
  }, [slicers, values]);

  const hasActive = activeSummaries.length > 0;

  return (
    <div className={cn("overflow-visible border-b border-gray-200 bg-white dark:border-gray-700 dark:bg-gray-900", className)}>
      <div className="flex flex-wrap items-center gap-2 px-4 py-2">
        {slicers.map((config) => (
          <SlicerControl
            key={config.key}
            config={config}
            selected={values[config.key] ?? []}
            onChange={(next) => onChange(config.key, next)}
            onClearOne={() => onChange(config.key, [])}
          />
        ))}
        {hasActive ? (
          <button
            type="button"
            aria-label="Clear all filters"
            onClick={onClear}
            className="ml-auto text-sm text-gray-500 underline hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
          >
            Clear All
          </button>
        ) : null}
      </div>
      {hasActive ? (
        <div className="flex flex-wrap items-center gap-2 bg-blue-50 px-4 py-1 text-xs text-blue-600 dark:bg-blue-950 dark:text-blue-400">
          <span className="shrink-0 font-medium">Filtered by:</span>
          {activeSummaries.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => onChange(item.key, [])}
              className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2 py-0.5 text-blue-700 hover:bg-white dark:bg-blue-900/40 dark:text-blue-200"
            >
              {item.label}: {item.summary}
              <X className="h-3 w-3" />
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
