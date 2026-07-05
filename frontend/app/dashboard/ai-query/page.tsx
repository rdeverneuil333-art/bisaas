"use client";

import { useEffect, useState } from "react";
import { Bot, Copy, ThumbsDown, ThumbsUp } from "lucide-react";
import { QueryBar } from "@/components/ai/QueryBar";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";
import { useUiStore } from "@/stores/uiStore";

type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  queryId?: string;
  timestamp: Date;
};

export default function AIQueryPage() {
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const user = useAuthStore((s) => s.user);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => setPageTitle("AI Assistant"), [setPageTitle]);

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
    } catch {
      setMessages((m) => [
        ...m,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          text: "Sorry, I could not answer that question right now.",
          timestamp: new Date(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const rate = async (queryId: string, rating: number) => {
    await apiClient.patch(`/ai/query/${queryId}/rating`, { rating });
  };

  return (
    <div
      className="flex h-[calc(100vh-8rem)] flex-col rounded-lg border bg-white dark:bg-slate-900"
      aria-label="AI assistant chat"
    >
      <div className="border-b p-4">
        <h2 className="text-lg font-semibold">AI Assistant</h2>
        <p className="text-sm text-slate-500">
          Ask any question about your contact centre performance
        </p>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-label="Chat messages">
        {messages.length === 0 && !loading && (
          <p className="text-center text-sm text-slate-500">
            Choose a suggested question below or type your own.
          </p>
        )}
        {messages.map((msg) =>
          msg.role === "user" ? (
            <div key={msg.id} className="flex justify-end">
              <div className="max-w-[80%] rounded-lg bg-brand-600 px-4 py-2 text-sm text-white">
                <p className="text-xs opacity-80">{user?.full_name ?? "You"}</p>
                <p>{msg.text}</p>
                <p className="mt-1 text-xs opacity-70">{msg.timestamp.toLocaleTimeString()}</p>
              </div>
            </div>
          ) : (
            <div key={msg.id} className="flex gap-2">
              <div
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 dark:bg-slate-700"
                aria-hidden
              >
                <Bot className="h-4 w-4" />
              </div>
              <div className="max-w-[80%] rounded-lg bg-slate-100 px-4 py-2 text-sm dark:bg-slate-800">
                <p className="animate-in fade-in">{msg.text}</p>
                <div className="mt-2 flex gap-2">
                  {msg.queryId && (
                    <>
                      <button
                        type="button"
                        onClick={() => void rate(msg.queryId!, 5)}
                        aria-label="Thumbs up"
                        className="rounded p-1 hover:bg-slate-200 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-700"
                      >
                        <ThumbsUp className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void rate(msg.queryId!, 1)}
                        aria-label="Thumbs down"
                        className="rounded p-1 hover:bg-slate-200 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-700"
                      >
                        <ThumbsDown className="h-4 w-4" />
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => void navigator.clipboard.writeText(msg.text)}
                    aria-label="Copy response"
                    className="rounded p-1 hover:bg-slate-200 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-700"
                  >
                    <Copy className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          )
        )}
        {loading && (
          <div className="flex gap-2 text-sm text-slate-500">
            <Bot className="h-4 w-4 animate-pulse" />
            <span>Analysing your data…</span>
          </div>
        )}
      </div>

      <QueryBar onSubmit={(q) => void ask(q)} loading={loading} showSuggestions={messages.length === 0} />
    </div>
  );
}
