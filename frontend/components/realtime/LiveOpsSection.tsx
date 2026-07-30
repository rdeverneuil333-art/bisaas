"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type Props = {
  title: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
  bordered?: boolean;
};

export function LiveOpsSection({
  title,
  subtitle,
  children,
  className,
  bordered = true,
}: Props) {
  return (
    <section
      className={cn(
        bordered &&
          "rounded-xl border border-slate-200/70 bg-white/40 p-4 shadow-sm dark:border-slate-700/70 dark:bg-slate-900/20",
        className
      )}
    >
      <div className="mb-4">
        <h2 className="section-title text-base">{title}</h2>
        {subtitle ? <p className="section-subtitle mt-0.5">{subtitle}</p> : null}
      </div>
      {children}
    </section>
  );
}
