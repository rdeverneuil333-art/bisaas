"use client";

import Link from "next/link";
import { Shield } from "lucide-react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { GlassCard } from "@/components/ui/GlassCard";

type AuthShellProps = {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  backHref?: string;
  backLabel?: string;
  heroTitle?: string;
  heroDescription?: string;
  heroBadge?: string;
};

export function AuthShell({
  title,
  subtitle,
  children,
  backHref,
  backLabel = "Back to sign in",
  heroTitle = "Contact center intelligence.",
  heroDescription = "Analyze performance, monitor live operations, and improve every interaction — unified BI for modern contact centers.",
  heroBadge = "Enterprise-grade security with MFA support",
}: AuthShellProps) {
  return (
    <div className="flex min-h-screen">
      <div className="relative hidden w-1/2 overflow-hidden bg-sidebar-gradient lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div className="absolute inset-0 bg-mesh-dark opacity-60" aria-hidden />
        <div className="relative max-w-lg">
          <BrandLogo variant="full" size="hero" priority />
          <h1 className="font-display mt-8 text-4xl font-semibold tracking-tight text-white">{heroTitle}</h1>
          <p className="mt-4 max-w-md text-lg text-slate-300">{heroDescription}</p>
        </div>
        <div className="relative flex items-center gap-2 text-sm text-slate-400">
          <Shield className="h-4 w-4" />
          {heroBadge}
        </div>
      </div>

      <div className="flex flex-1 items-center justify-center bg-mesh-light px-6 py-12 dark:bg-brand-950">
        <div className="w-full max-w-md animate-slide-up">
          <div className="mb-8 lg:hidden">
            <BrandLogo variant="compact" surface="light" priority />
            <p className="mt-2 text-sm text-slate-500">Analyze · Improve</p>
          </div>

          <GlassCard className="shadow-card">
            <div className="mb-6">
              <h2 className="font-display text-xl font-semibold text-slate-900 dark:text-white">{title}</h2>
              <p className="section-subtitle mt-1">{subtitle}</p>
            </div>

            {children}

            {backHref && (
              <p className="mt-6 text-center text-sm">
                <Link
                  href={backHref}
                  className="font-medium text-brand-600 hover:text-brand-700 dark:text-accent"
                >
                  {backLabel}
                </Link>
              </p>
            )}
          </GlassCard>
        </div>
      </div>
    </div>
  );
}

export function AuthError({ message }: { message: string }) {
  return (
    <p
      className="rounded-xl bg-critical-light px-3 py-2 text-sm text-critical-dark dark:bg-critical-dark/20 dark:text-critical-light"
      role="alert"
    >
      {message}
    </p>
  );
}

export function AuthSuccess({ message }: { message: string }) {
  return (
    <div className="rounded-xl bg-good-light/80 px-4 py-3 text-center text-sm text-good-dark dark:bg-good-dark/20 dark:text-good-light">
      {message}
    </div>
  );
}

export function AuthLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-mesh-light dark:bg-brand-950">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
    </div>
  );
}
