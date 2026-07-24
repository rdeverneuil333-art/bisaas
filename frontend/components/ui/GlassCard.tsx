"use client";

import {
  LiquidGlassCard,
  type LiquidGlassCardProps,
} from "@/components/kokonutui/liquid-glass-card";
import { cn } from "@/lib/utils";

type Props = LiquidGlassCardProps & {
  interactive?: boolean;
  padding?: boolean;
};

const glassSurfaceClass =
  "rounded-2xl border border-slate-200/80 bg-white/60 shadow-soft backdrop-blur-2xl ring-1 ring-inset ring-white/70 dark:border-slate-500/45 dark:bg-brand-900/45 dark:ring-white/10";

export function GlassCard({
  className,
  interactive,
  padding = true,
  glassSize,
  glassEffect = false,
  children,
  ...props
}: Props) {
  return (
    <LiquidGlassCard
      glassEffect={glassEffect}
      glassSize={glassSize ?? (padding ? "default" : "sm")}
      className={cn(
        glassSurfaceClass,
        interactive &&
          "cursor-pointer transition-all duration-200 hover:border-brand-300/60 hover:bg-white/72 hover:shadow-card dark:hover:border-accent/40 dark:hover:bg-brand-900/55",
        !padding && "!p-0",
        className
      )}
      {...props}
    >
      {children}
    </LiquidGlassCard>
  );
}
