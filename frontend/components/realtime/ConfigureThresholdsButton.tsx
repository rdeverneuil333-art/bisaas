"use client";

import { Settings } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

type Props = {
  onClick: () => void;
  className?: string;
  size?: "sm" | "md" | "lg";
};

export function ConfigureThresholdsButton({ onClick, className, size = "sm" }: Props) {
  return (
    <Button
      type="button"
      variant="secondary"
      size={size}
      onClick={onClick}
      className={cn(
        "border-white/20 bg-white/10 text-white hover:bg-white/20",
        className
      )}
    >
      <Settings className="h-4 w-4" />
      Configure Thresholds
    </Button>
  );
}
