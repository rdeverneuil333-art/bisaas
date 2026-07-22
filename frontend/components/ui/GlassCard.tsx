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
  "rounded-2xl border border-slate-200/70 bg-white/75 shadow-soft backdrop-blur-xl ring-0 dark:border-slate-600/50 dark:bg-brand-900/55";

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
          "cursor-pointer transition-all duration-200 hover:border-brand-300/60 hover:bg-white/85 hover:shadow-card dark:hover:border-accent/40 dark:hover:bg-brand-900/65",
        !padding && "!p-0",
        className
      )}
      {...props}
    >
      {children}
    </LiquidGlassCard>
  );
}
