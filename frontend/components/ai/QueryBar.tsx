"use client";

import { FormEvent, KeyboardEvent, useState } from "react";
import { Loader2, Send, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

const SUGGESTIONS = [
  {
    title: "Busiest hour",
    question: "What was my busiest hour today?",
  },
  {
    title: "SLA compliance",
    question: "Which queue has the worst SLA compliance this week?",
  },
  {
    title: "Top agents",
    question: "Who are my top 3 agents by CSAT this month?",
  },
  {
    title: "Abandon trend",
    question: "How does today's abandon rate compare to last week?",
  },
  {
    title: "Handle time",
    question: "What is my average handle time trend over the last 30 days?",
  },
];

type Props = {
  onSubmit: (question: string) => void;
  loading: boolean;
  showSuggestions: boolean;
};

export function QueryBar({ onSubmit, loading, showSuggestions }: Props) {
  const [text, setText] = useState("");

  const submit = () => {
    const q = text.trim();
    if (!q || loading) return;
    onSubmit(q);
    setText("");
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="border-t border-slate-200/80 bg-slate-50/50 p-4 dark:border-slate-700/60 dark:bg-brand-950/40">
      {showSuggestions && (
        <div className="mb-4">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <Sparkles className="h-3.5 w-3.5 text-accent" />
            Suggested questions
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {SUGGESTIONS.map((s) => (
              <button
                key={s.question}
                type="button"
                onClick={() => onSubmit(s.question)}
                className="rounded-xl border border-slate-200/80 bg-white px-3 py-2.5 text-left text-sm transition hover:border-brand-300 hover:shadow-soft dark:border-slate-600 dark:bg-brand-900/40 dark:hover:border-accent/40"
                aria-label={`Suggested question: ${s.question}`}
              >
                <span className="font-medium text-slate-800 dark:text-slate-100">{s.title}</span>
                <span className="mt-0.5 block text-xs text-slate-500 line-clamp-2">{s.question}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          submit();
        }}
        className="flex items-end gap-2"
      >
        <div className="relative min-w-0 flex-1">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Ask about volumes, SLA, agents, trends…"
            rows={2}
            className="input-field resize-none pr-12"
            aria-label="Ask a question about contact centre performance"
            disabled={loading}
          />
          <span className="pointer-events-none absolute bottom-2.5 right-3 text-[10px] text-slate-400">
            ⌘↵
          </span>
        </div>
        <Button
          type="submit"
          disabled={loading || !text.trim()}
          className="h-11 w-11 shrink-0 rounded-xl p-0"
          aria-label="Send question"
        >
          {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
        </Button>
      </form>
    </div>
  );
}

export function TypingIndicator() {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-accent text-white">
        <Sparkles className="h-4 w-4" />
      </div>
      <div className="rounded-2xl rounded-tl-md border border-slate-200/80 bg-white px-4 py-3 shadow-soft dark:border-slate-600 dark:bg-brand-900/60">
        <div className="flex items-center gap-1.5">
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500 [animation-delay:-0.2s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500 [animation-delay:-0.1s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500" />
          <span className="ml-2 text-sm text-slate-500">Analysing your data…</span>
        </div>
      </div>
    </div>
  );
}

export function SuggestionGrid({ onSelect }: { onSelect: (q: string) => void }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-600 to-accent text-white shadow-card">
        <Sparkles className="h-7 w-7" />
      </div>
      <h3 className="font-display text-lg font-semibold text-slate-900 dark:text-white">
        How can I help you today?
      </h3>
      <p className="mt-1 text-sm text-slate-500">
        Ask natural-language questions about queues, agents, SLA, and customer experience.
      </p>
      <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s.question}
            type="button"
            onClick={() => onSelect(s.question)}
            className={cn(
              "rounded-xl border border-slate-200/80 bg-white px-4 py-3 text-sm transition",
              "hover:border-brand-300 hover:shadow-soft dark:border-slate-600 dark:bg-brand-900/40"
            )}
          >
            <span className="font-medium text-slate-800 dark:text-slate-100">{s.title}</span>
            <span className="mt-1 block text-xs text-slate-500">{s.question}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
