"use client";

import { useCallback, useEffect, useState } from "react";
import { GripVertical } from "lucide-react";
import { cn } from "@/lib/utils";

type Props = {
  orderedKeys: string[];
  onReorder: (fromKey: string, toKey: string) => void;
  renderTile: (key: string) => React.ReactNode;
  density?: "default" | "dense";
};

function resolveDropTarget(clientX: number, clientY: number, excludeKey: string): string | null {
  const tiles = document.querySelectorAll<HTMLElement>("[data-metric-key]");
  for (const tile of tiles) {
    const key = tile.dataset.metricKey;
    if (!key || key === excludeKey) continue;
    const rect = tile.getBoundingClientRect();
    if (
      clientX >= rect.left &&
      clientX <= rect.right &&
      clientY >= rect.top &&
      clientY <= rect.bottom
    ) {
      return key;
    }
  }
  return null;
}

export function reorderKeys(order: string[], fromKey: string, toKey: string): string[] {
  const fromIdx = order.indexOf(fromKey);
  const toIdx = order.indexOf(toKey);
  if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return order;
  const next = [...order];
  next.splice(fromIdx, 1);
  next.splice(toIdx, 0, fromKey);
  return next;
}

export function LiveMetricGrid({ orderedKeys, onReorder, renderTile, density = "default" }: Props) {
  const [dragFrom, setDragFrom] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState<string | null>(null);

  const finishDrag = useCallback(
    (clientX: number, clientY: number) => {
      if (!dragFrom) return;
      const target = resolveDropTarget(clientX, clientY, dragFrom);
      if (target) onReorder(dragFrom, target);
      setDragFrom(null);
      setDragOver(null);
      document.body.style.cursor = "";
    },
    [dragFrom, onReorder]
  );

  useEffect(() => {
    if (!dragFrom) return;

    const onPointerMove = (e: PointerEvent) => {
      setDragOver(resolveDropTarget(e.clientX, e.clientY, dragFrom));
    };
    const onPointerUp = (e: PointerEvent) => {
      finishDrag(e.clientX, e.clientY);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setDragFrom(null);
        setDragOver(null);
        document.body.style.cursor = "";
      }
    };

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [dragFrom, finishDrag]);

  const startDrag = (key: string, e: React.PointerEvent) => {
    if (e.button !== 0) return;
    e.preventDefault();
    setDragFrom(key);
    setDragOver(null);
    document.body.style.cursor = "grabbing";
  };

  return (
    <div
      className={cn(
        "grid gap-3",
        density === "dense"
          ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6"
          : "sm:grid-cols-2 lg:grid-cols-3"
      )}
    >
      {orderedKeys.map((key) => {
        const tile = renderTile(key);
        if (!tile) return null;
        return (
          <div
            key={key}
            data-metric-key={key}
            onPointerDown={(e) => {
              if (e.button !== 0) return;
              const target = e.target as HTMLElement;
              if (target.closest("button, a, input, label")) return;
              startDrag(key, e);
            }}
            className={cn(
              "relative cursor-grab rounded-lg transition-shadow active:cursor-grabbing",
              dragFrom === key && "z-10 opacity-50 ring-2 ring-brand-400",
              dragOver === key && "ring-2 ring-brand-500"
            )}
          >
            <div
              className="absolute left-1 top-1 z-20 rounded p-1 text-slate-400"
              aria-hidden
            >
              <GripVertical className="h-4 w-4" />
            </div>
            <div className="pl-5">{tile}</div>
          </div>
        );
      })}
    </div>
  );
}
