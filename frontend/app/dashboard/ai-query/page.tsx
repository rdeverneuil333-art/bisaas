"use client";

import { useEffect, useRef, useState } from "react";
import { Bot, Copy, Sparkles, ThumbsDown, ThumbsUp, User } from "lucide-react";
import { isAxiosError } from "axios";
import toast from "react-hot-toast";
import { QueryBar, SuggestionGrid, TypingIndicator } from "@/components/ai/QueryBar";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";
import { cn } from "@/lib/utils";

type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  queryId?: string;
  timestamp: Date;
  isError?: boolean;
};

function formatAiError(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: string } | undefined)?.detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
  }
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return "Sorry, I could not answer that question right now.";
}

export default function AIQueryPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const user = useAuthStore((s) => s.user);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => setPageTitle("AI Assistant"), [setPageTitle]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, loading]);

  const ask = async (question: string) => {
    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      text: question,
      timestamp: new Date(),
    };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);
    try {
      const { data } = await apiClient.post("/ai/query", { question });
      setMessages((m) => [
        ...m,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: data.answer,
          queryId: data.query_id,
          timestamp: new Date(),
        },
      ]);
    } catch (error) {
      setMessages((m) => [
        ...m,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: formatAiError(error),
          timestamp: new Date(),
          isError: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const rate = async (queryId: string, rating: number) => {
    await apiClient.patch(`/ai/query/${queryId}/rating`, { rating });
    toast.success(rating >= 3 ? "Thanks for the feedback!" : "Feedback recorded.");
  };

  const copyText = async (text: string) => {
    await navigator.clipboard.writeText(text);
    toast.success("Copied to clipboard");
  };

  return (
    <div
      className="flex h-[calc(100vh-10rem)] flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card dark:border-slate-700/60 dark:bg-brand-900/30"
      aria-label="AI assistant chat"
    >
      <div className="border-b border-slate-200/80 bg-gradient-to-r from-brand-600 to-brand-700 px-5 py-4 text-white dark:from-brand-800 dark:to-brand-900">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/15">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-display text-lg font-semibold">AI Assistant</h2>
            <p className="text-sm text-white/80">
              Natural-language insights across your contact centre data
            </p>
          </div>
        </div>
      </div>

      <div
        ref={scrollRef}
        className="scrollbar-thin flex-1 space-y-5 overflow-y-auto p-5"
        aria-label="Chat messages"
      >
        {messages.length === 0 && !loading && <SuggestionGrid onSelect={(q) => void ask(q)} />}

        {messages.map((msg) =>
          msg.role === "user" ? (
            <div key={msg.id} className="flex justify-end gap-3">
              <div className="max-w-[85%] rounded-2xl rounded-tr-md bg-gradient-to-br from-brand-600 to-brand-700 px-4 py-3 text-sm text-white shadow-soft">
                <p className="mb-1 flex items-center justify-end gap-1 text-xs text-white/70">
                  {user?.full_name ?? "You"}
                  <User className="h-3 w-3" />
                </p>
                <p className="whitespace-pre-wrap">{msg.text}</p>
                <p className="mt-2 text-right text-[10px] text-white/60">
                  {msg.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </p>
              </div>
            </div>
          ) : (
            <div key={msg.id} className="flex items-start gap-3">
              <div
                className={cn(
                  "flex h-9 w-9 shrink-0 items-center justify-center rounded-xl",
                  msg.isError
                    ? "bg-critical/10 text-critical"
                    : "bg-gradient-to-br from-brand-600 to-accent text-white"
                )}
                aria-hidden
              >
                <Bot className="h-4 w-4" />
              </div>
              <div
                className={cn(
                  "max-w-[85%] rounded-2xl rounded-tl-md px-4 py-3 text-sm shadow-soft",
                  msg.isError
                    ? "border border-critical/30 bg-critical-light/50 text-critical-dark dark:bg-critical-dark/10 dark:text-critical-light"
                    : "border border-slate-200/80 bg-white dark:border-slate-600 dark:bg-brand-900/50"
                )}
              >
                <p className="whitespace-pre-wrap leading-relaxed">{msg.text}</p>
                <div className="mt-3 flex items-center gap-1 border-t border-slate-100 pt-2 dark:border-slate-700/60">
                  {msg.queryId && !msg.isError && (
                    <>
                      <button
                        type="button"
                        onClick={() => void rate(msg.queryId!, 5)}
                        aria-label="Helpful response"
                        className="btn-ghost rounded-lg p-1.5"
                      >
                        <ThumbsUp className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void rate(msg.queryId!, 1)}
                        aria-label="Unhelpful response"
                        className="btn-ghost rounded-lg p-1.5"
                      >
                        <ThumbsDown className="h-4 w-4" />
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => void copyText(msg.text)}
                    aria-label="Copy response"
                    className="btn-ghost rounded-lg p-1.5"
                  >
                    <Copy className="h-4 w-4" />
                  </button>
                  <span className="ml-auto text-[10px] text-slate-400">
                    {msg.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>
              </div>
            </div>
          )
        )}

        {loading && <TypingIndicator />}
      </div>

      <QueryBar
        onSubmit={(q) => void ask(q)}
        loading={loading}
        showSuggestions={messages.length === 0}
      />
    </div>
  );
}
