"use client";

import { cn } from "@/lib/utils";
import { GlassCard } from "@/components/ui/GlassCard";

export type AgentPresenceRow = {
  agent_id: string;
  name: string;
  team_name: string;
  status: "available" | "on_call" | "acw" | "offline";
};

const STATUS_LABEL: Record<AgentPresenceRow["status"], string> = {
  available: "Available",
  on_call: "In Call",
  acw: "ACW",
  offline: "Offline",
};

const STATUS_STYLE: Record<AgentPresenceRow["status"], string> = {
  available: "bg-good/15 text-good border-good/30",
  on_call: "bg-brand-100 text-brand-700 border-brand-200 dark:bg-brand-900/40 dark:text-brand-300",
  acw: "bg-warn/15 text-warn border-warn/30",
  offline: "bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800 dark:text-slate-400",
};

type Props = {
  agents: AgentPresenceRow[];
};

export function AgentPresenceTable({ agents }: Props) {
  if (agents.length === 0) {
    return (
      <GlassCard className="p-6 text-center text-sm text-slate-500">
        No agent presence data
      </GlassCard>
    );
  }

  return (
    <GlassCard padding={false} className="overflow-hidden shadow-sm">
      <div className="max-h-72 overflow-y-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500 dark:bg-slate-800">
            <tr>
              <th className="px-3 py-2">Agent</th>
              <th className="px-3 py-2">Team</th>
              <th className="px-3 py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {agents.map((agent) => (
              <tr key={agent.agent_id} className="border-t border-slate-100 dark:border-slate-800">
                <td className="px-3 py-2 font-medium">{agent.name}</td>
                <td className="px-3 py-2 text-slate-500">{agent.team_name}</td>
                <td className="px-3 py-2">
                  <span
                    className={cn(
                      "inline-flex rounded-full border px-2 py-0.5 text-xs font-medium",
                      STATUS_STYLE[agent.status]
                    )}
                  >
                    {STATUS_LABEL[agent.status]}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassCard>
  );
}
