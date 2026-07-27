import { type ReactNode } from "react";
import { Inbox } from "lucide-react";
import { GlassCard } from "@/components/ui/GlassCard";

type Props = {
  title: string;
  description?: string;
  action?: ReactNode;
};

export function EmptyState({ title, description, action }: Props) {
  return (
    <GlassCard className="flex flex-col items-center justify-center border-dashed py-12 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100/80 dark:bg-brand-800/50">
        <Inbox className="h-7 w-7 text-slate-400" aria-hidden />
      </div>
      <p className="font-display text-base font-semibold text-slate-800 dark:text-slate-100">{title}</p>
      {description ? (
        <p className="mt-1 max-w-sm text-sm text-slate-500 dark:text-slate-400">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </GlassCard>
  );
}
