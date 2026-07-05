"use client";

import { FormEvent, KeyboardEvent, useState } from "react";
import { Loader2, Send } from "lucide-react";

const SUGGESTIONS = [
  "What was my busiest hour today?",
  "Which queue has the worst SLA compliance this week?",
  "Who are my top 3 agents by CSAT this month?",
  "How does today's abandon rate compare to last week?",
  "What is my average handle time trend over the last 30 days?",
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
    <div className="border-t bg-white p-4 dark:bg-slate-900">
      {showSuggestions && (
        <div className="mb-3 flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onSubmit(s)}
              className="rounded-full border px-3 py-1 text-xs hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
              aria-label={`Suggested question: ${s}`}
            >
              {s}
            </button>
          ))}
        </div>
      )}
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          submit();
        }}
        className="flex gap-2"
      >
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask a question... e.g. Why did my abandon rate spike on Wednesday?"
          rows={2}
          className="flex-1 resize-none rounded-lg border px-3 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500 dark:bg-slate-800"
          aria-label="Ask a question about contact centre performance"
          disabled={loading}
        />
        <button
          type="submit"
          disabled={loading || !text.trim()}
          className="flex h-10 w-10 items-center justify-center self-end rounded-lg bg-brand-600 text-white focus-visible:ring-2 focus-visible:ring-brand-500 disabled:opacity-50"
          aria-label="Send question"
        >
          {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
        </button>
      </form>
    </div>
  );
}
