"use client";

import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { GlassCard } from "@/components/ui/GlassCard";

export function ErrorCard({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <GlassCard
      className="flex flex-col items-center justify-center gap-4 border-critical/20 bg-critical-light/30 text-center dark:bg-critical-dark/10"
      role="alert"
    >
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-critical/10">
        <AlertCircle className="h-6 w-6 text-critical" aria-hidden />
      </div>
      <p className="max-w-md text-sm text-slate-700 dark:text-slate-200">{message}</p>
      {onRetry && (
        <Button variant="primary" onClick={onRetry} className="gap-2">
          <RefreshCw className="h-4 w-4" />
          Try again
        </Button>
      )}
    </GlassCard>
  );
}
