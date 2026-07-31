"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, Database } from "lucide-react";
import { cn } from "@/lib/utils";

const HELP_LINKS = [
  { href: "/dashboard/help", label: "User Guide", icon: BookOpen },
  { href: "/dashboard/help/metrics-dictionary", label: "Metrics Dictionary", icon: Database },
] as const;

export function HelpSubnav() {
  const pathname = usePathname();

  return (
    <nav
      className="flex flex-wrap gap-2 border-b border-slate-200/80 pb-4 dark:border-slate-700"
      aria-label="Help sections"
    >
      {HELP_LINKS.map(({ href, label, icon: Icon }) => {
        const active = pathname === href;
        return (
          <Link
            key={href}
            href={href}
            className={cn(
              "inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition",
              active
                ? "bg-brand-600 text-white shadow-soft dark:bg-accent dark:text-brand-900"
                : "bg-slate-100 text-slate-700 hover:bg-brand-50 hover:text-brand-800 dark:bg-brand-900/40 dark:text-slate-200 dark:hover:bg-brand-900/60 dark:hover:text-white"
            )}
            aria-current={active ? "page" : undefined}
          >
            <Icon className="h-4 w-4" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
