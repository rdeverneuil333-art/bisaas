"use client";

import { useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { GlassCard } from "@/components/ui/GlassCard";
import { cn } from "@/lib/utils";

type Props = {
  id: string;
  title: string;
  description?: string;
  action?: ReactNode;
  defaultExpanded?: boolean;
  className?: string;
  children: ReactNode;
};

export function CollapsibleSection({
  id,
  title,
  description,
  action,
  defaultExpanded = true,
  className,
  children,
}: Props) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  return (
    <GlassCard className={className}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="flex min-w-0 flex-1 items-start gap-2 rounded-xl text-left transition hover:bg-slate-50/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40 dark:hover:bg-brand-800/30"
          aria-expanded={expanded}
          aria-controls={`section-${id}`}
          aria-label={`${expanded ? "Collapse" : "Expand"} ${title}`}
        >
          <ChevronDown
            className={cn(
              "mt-1 h-4 w-4 shrink-0 text-slate-400 transition-transform duration-200",
              expanded && "rotate-180"
            )}
            aria-hidden
          />
          <div className="min-w-0">
            <h2 className="section-title">{title}</h2>
            {description ? <p className="section-subtitle mt-1">{description}</p> : null}
          </div>
        </button>
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>
      {expanded ? (
        <div id={`section-${id}`} className="mt-4">
          {children}
        </div>
      ) : null}
    </GlassCard>
  );
}
