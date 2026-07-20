"use client";

import Image from "next/image";
import { cn } from "@/lib/utils";
import type { HelpGuideSection } from "@/lib/helpGuideContent";

type Props = {
  section: HelpGuideSection;
  className?: string;
};

export function HelpGuideSectionView({ section, className }: Props) {
  return (
    <section id={section.id} className={cn("scroll-mt-28", className)}>
      <h3 className="font-display text-xl font-semibold text-slate-900 dark:text-white">{section.title}</h3>
      {section.summary ? <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{section.summary}</p> : null}
      {section.paragraphs?.map((paragraph) => (
        <p key={paragraph} className="mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          {paragraph}
        </p>
      ))}
      {section.image ? (
        <figure className="mt-4 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-soft dark:border-slate-700 dark:bg-brand-900/30">
          <Image
            src={section.image.src}
            alt={section.image.alt}
            width={1280}
            height={720}
            className="h-auto w-full"
          />
          {section.image.caption ? (
            <figcaption className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
              {section.image.caption}
            </figcaption>
          ) : null}
        </figure>
      ) : null}
      {section.images?.map((image) => (
        <figure
          key={image.src}
          className="mt-4 overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-soft dark:border-slate-700 dark:bg-brand-900/30"
        >
          <Image src={image.src} alt={image.alt} width={1280} height={720} className="h-auto w-full" />
          {image.caption ? (
            <figcaption className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
              {image.caption}
            </figcaption>
          ) : null}
        </figure>
      ))}
      {section.bullets && section.bullets.length > 0 ? (
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
          {section.bullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : null}
      {section.table ? (
        <div className="mt-4 overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-700">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500 dark:bg-brand-900/50 dark:text-slate-400">
              <tr>
                {section.table.headers.map((header) => (
                  <th key={header} className="px-4 py-3 font-semibold">
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {section.table.rows.map((row) => (
                <tr key={row.join("|")} className="border-t border-slate-100 dark:border-slate-800">
                  {row.map((cell) => (
                    <td key={cell} className="px-4 py-3 text-slate-700 dark:text-slate-200">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
