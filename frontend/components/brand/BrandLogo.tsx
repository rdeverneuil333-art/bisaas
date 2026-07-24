"use client";

import Image from "next/image";
import { cn } from "@/lib/utils";

type Props = {
  variant?: "full" | "mark" | "compact";
  /** Use "light" on pale page backgrounds where white logo text would not read. */
  surface?: "dark" | "light";
  /** Controls max height for the full logo treatment. */
  size?: "sidebar" | "hero";
  href?: string;
  className?: string;
  priority?: boolean;
};

const LOGO_SRC = "/ccpulse-logo.png";
const MARK_SRC = "/ccpulse-mark.png";
const LOGO_WIDTH = 902;
const LOGO_HEIGHT = 355;
const MARK_SIZE = 288;

function LogoWordmark({ className }: { className?: string }) {
  return (
    <div className={className}>
      <p className="font-display text-xl font-bold tracking-tight">
        <span className="text-brand-800 dark:text-white">CC</span>
        <span className="bg-brand-gradient bg-clip-text text-transparent">Pulse</span>
      </p>
      <p className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500">
        Analyze · Improve
      </p>
    </div>
  );
}

export function BrandLogo({
  variant = "full",
  surface = "dark",
  size = "sidebar",
  href,
  className,
  priority = false,
}: Props) {
  const image =
    variant === "mark" ? (
      <Image
        src={MARK_SRC}
        alt="CCPulse"
        width={MARK_SIZE}
        height={MARK_SIZE}
        className={cn("h-10 w-10 shrink-0", className)}
        priority={priority}
        unoptimized
      />
    ) : variant === "compact" && surface === "light" ? (
      <div className={cn("flex items-center gap-3", className)}>
        <Image
          src={MARK_SRC}
          alt=""
          width={MARK_SIZE}
          height={MARK_SIZE}
          className="h-9 w-9 shrink-0"
          aria-hidden
          priority={priority}
          unoptimized
        />
        <LogoWordmark />
      </div>
    ) : variant === "compact" ? (
      <Image
        src={LOGO_SRC}
        alt="CCPulse"
        width={LOGO_WIDTH}
        height={LOGO_HEIGHT}
        className={cn("h-9 w-auto max-w-full", className)}
        priority={priority}
        unoptimized
      />
    ) : (
      <Image
        src={LOGO_SRC}
        alt="CCPulse — Contact center intelligence"
        width={LOGO_WIDTH}
        height={LOGO_HEIGHT}
        className={cn(
          "h-auto w-full max-w-full",
          size === "sidebar" ? "max-h-[3.75rem]" : "max-h-[6rem]",
          className
        )}
        priority={priority}
        unoptimized
      />
    );

  if (href) {
    return (
      <a href={href} className="block min-w-0" aria-label="CCPulse home">
        {image}
      </a>
    );
  }

  return image;
}
