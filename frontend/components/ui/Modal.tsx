"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

type Props = {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  eyebrow?: string;
  children?: ReactNode;
  footer?: ReactNode;
  className?: string;
  panelClassName?: string;
  size?: "sm" | "md" | "lg" | "xl";
  placement?: "center" | "drawer";
};

const centerSizeClass = {
  sm: "max-w-md",
  md: "max-w-lg",
  lg: "max-w-2xl",
  xl: "max-w-5xl",
};

const drawerSizeClass = {
  sm: "max-w-sm",
  md: "max-w-md",
  lg: "max-w-lg",
  xl: "max-w-5xl",
};

export function Modal({
  open,
  onClose,
  title,
  description,
  eyebrow,
  children,
  footer,
  className,
  panelClassName,
  size = "md",
  placement = "center",
}: Props) {
  const titleId = useId();
  const descriptionId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const isDrawer = placement === "drawer";

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    panelRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      previous?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  const header = (
    <div
      className={cn(
        "flex shrink-0 items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 dark:border-slate-700",
        isDrawer && "border-slate-200 dark:border-slate-800"
      )}
    >
      <div className="min-w-0">
        {eyebrow ? (
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">{eyebrow}</p>
        ) : null}
        <h2 id={titleId} className="font-display text-lg font-semibold text-slate-900 dark:text-white">
          {title}
        </h2>
        {description ? (
          <p id={descriptionId} className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {description}
          </p>
        ) : null}
      </div>
      <button
        type="button"
        onClick={onClose}
        className="btn-ghost rounded-full p-2"
        aria-label="Close dialog"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );

  const body = children ? (
    <div className={cn("px-5 py-4", isDrawer && "min-h-0 flex-1 overflow-y-auto")}>{children}</div>
  ) : null;

  const footerNode = footer ? (
    <div className="flex shrink-0 justify-end gap-2 border-t border-slate-100 px-5 py-4 dark:border-slate-700">
      {footer}
    </div>
  ) : null;

  if (isDrawer) {
    return (
      <div
        className={cn("fixed inset-0 z-50 flex justify-end bg-black/30", className)}
        onClick={onClose}
        role="presentation"
      >
        <div
          ref={panelRef}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          aria-describedby={description ? descriptionId : undefined}
          className={cn(
            "flex h-full w-full flex-col bg-white shadow-xl outline-none dark:bg-brand-900",
            drawerSizeClass[size],
            panelClassName
          )}
          onClick={(event) => event.stopPropagation()}
        >
          {header}
          {body}
          {footerNode}
        </div>
      </div>
    );
  }

  return (
    <div
      className={cn("fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4", className)}
      onClick={onClose}
      role="presentation"
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        className={cn(
          "flex max-h-[90vh] w-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-float outline-none dark:border-slate-700 dark:bg-brand-900",
          centerSizeClass[size],
          panelClassName
        )}
        onClick={(event) => event.stopPropagation()}
      >
        {header}
        {body ? <div className="min-h-0 overflow-y-auto">{body}</div> : null}
        {footerNode}
      </div>
    </div>
  );
}
