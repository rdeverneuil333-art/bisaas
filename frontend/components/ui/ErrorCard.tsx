"use client";

import { AlertCircle } from "lucide-react";

export function ErrorCard({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-3 rounded-lg border border-critical/30 bg-critical/5 p-6 text-center dark:bg-critical/10"
      role="alert"
    >
      <AlertCircle className="h-8 w-8 text-critical" aria-hidden />
      <p className="text-sm text-slate-700 dark:text-slate-200">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md bg-brand-600 px-4 py-2 text-sm text-white focus-visible:ring-2 focus-visible:ring-brand-500"
          aria-label="Retry loading data"
        >
          Retry
        </button>
      )}
    </div>
  );
}
