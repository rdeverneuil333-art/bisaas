"use client";

import type { ReactNode } from "react";

type Props = {
  title: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
};

export function LiveOpsSection({ title, subtitle, children, className }: Props) {
  return (
    <section className={className}>
      <div className="mb-4">
        <h2 className="section-title text-base">{title}</h2>
        {subtitle ? <p className="section-subtitle mt-0.5">{subtitle}</p> : null}
      </div>
      {children}
    </section>
  );
}
