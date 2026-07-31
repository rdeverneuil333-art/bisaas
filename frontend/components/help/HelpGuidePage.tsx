"use client";

import { useEffect, useMemo, useState } from "react";
import { BookOpen, Download, Search } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { HelpGuideSectionView } from "@/components/help/HelpGuideSectionView";
import { HelpSubnav } from "@/components/help/HelpSubnav";
import {
  HELP_GUIDE_CHAPTERS,
  HELP_GUIDE_META,
  HELP_GUIDE_TOC,
} from "@/lib/helpGuideContent";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import toast from "react-hot-toast";
import { cn } from "@/lib/utils";

export function HelpGuidePage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [query, setQuery] = useState("");
  const [downloading, setDownloading] = useState(false);

  useEffect(() => setPageTitle("Help"), [setPageTitle]);

  const filteredChapters = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return HELP_GUIDE_CHAPTERS;
    return HELP_GUIDE_CHAPTERS.map((chapter) => ({
      ...chapter,
      sections: chapter.sections.filter((section) => {
        const haystack = [
          chapter.title,
          section.title,
          section.summary ?? "",
          ...(section.paragraphs ?? []),
          ...(section.bullets ?? []),
        ]
          .join(" ")
          .toLowerCase();
        return haystack.includes(q);
      }),
    })).filter((chapter) => chapter.sections.length > 0);
  }, [query]);

  const downloadPdf = async () => {
    setDownloading(true);
    try {
      const res = await apiClient.get("/help/guide.pdf", { responseType: "blob" });
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "CCPulse_User_Guide.pdf";
      anchor.click();
      URL.revokeObjectURL(url);
      toast.success("User guide PDF downloaded.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not download PDF");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 lg:flex-row">
      <aside className="lg:w-72 lg:shrink-0">
        <Card className="lg:sticky lg:top-24">
          <div className="flex items-center gap-2 text-brand-700 dark:text-accent">
            <BookOpen className="h-5 w-5" aria-hidden />
            <p className="text-sm font-semibold">On this page</p>
          </div>
          <div className="relative mt-3">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search help…"
              className="input-field pl-9 text-sm"
              aria-label="Search help topics"
            />
          </div>
          <nav className="mt-4 max-h-[28rem] space-y-1 overflow-y-auto text-sm" aria-label="Help table of contents">
            {HELP_GUIDE_TOC.filter((item) => {
              if (!query.trim()) return true;
              return item.label.toLowerCase().includes(query.trim().toLowerCase());
            }).map((item) => (
              <a
                key={item.id}
                href={`#${item.id}`}
                className={cn(
                  "block rounded-lg px-2 py-1.5 text-slate-600 transition hover:bg-brand-50 hover:text-brand-800 dark:text-slate-300 dark:hover:bg-brand-900/40 dark:hover:text-white",
                  item.level === 1 ? "font-semibold text-slate-800 dark:text-white" : "pl-4"
                )}
              >
                {item.label}
              </a>
            ))}
          </nav>
        </Card>
      </aside>

      <div className="min-w-0 flex-1 space-y-8">
        <HelpSubnav />

        <Card>
          <SectionHeader
            title={HELP_GUIDE_META.title}
            description={`${HELP_GUIDE_META.subtitle} · Version ${HELP_GUIDE_META.version} · Updated ${HELP_GUIDE_META.updated}`}
            action={
              <Button onClick={() => void downloadPdf()} disabled={downloading} className="gap-2">
                <Download className="h-4 w-4" aria-hidden />
                {downloading ? "Preparing PDF…" : "Download PDF"}
              </Button>
            }
          />
          <p className="mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            This guide explains how to use CCPulse for historical analytics, custom reports, live operations,
            dashboards, administration, and metrics reference. Use the Metrics Dictionary tab for the full
            data dictionary. Screenshots illustrate key screens; download the PDF for an offline copy.
          </p>
        </Card>

        {filteredChapters.map((chapter) => (
          <Card key={chapter.id} id={chapter.id} className="scroll-mt-28 space-y-6">
            <h2 className="font-display text-2xl font-semibold text-slate-900 dark:text-white">{chapter.title}</h2>
            {chapter.sections.map((section) => (
              <HelpGuideSectionView key={section.id} section={section} />
            ))}
          </Card>
        ))}

        {filteredChapters.length === 0 && (
          <Card className="text-sm text-slate-500">No help topics match your search.</Card>
        )}
      </div>
    </div>
  );
}
