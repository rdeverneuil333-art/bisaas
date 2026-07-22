import Link from "next/link";
import { Plug, RefreshCw, LineChart } from "lucide-react";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { GlassCard } from "@/components/ui/GlassCard";

export function OnboardingScreen({ tenantName }: { tenantName: string }) {
  return (
    <GlassCard padding={false} className="mx-auto max-w-lg p-8 text-center shadow-card">
      <div className="mx-auto max-w-xs">
        <BrandLogo variant="compact" surface="light" className="mx-auto justify-center" />
      </div>
      <h2 className="mt-6 text-2xl font-bold">Welcome to {tenantName}</h2>
      <p className="mt-2 text-slate-600 dark:text-slate-400">
        Connect your contact centre platform to start seeing performance insights.
      </p>
      <ol className="mt-8 space-y-6 text-left">
        <li className="flex gap-3">
          <Plug className="h-6 w-6 text-brand-600" aria-hidden />
          <div>
            <p className="font-medium">1. Connect your CCaaS</p>
            <p className="text-sm text-slate-500">Link Aircall, Amazon Connect, or more.</p>
          </div>
        </li>
        <li className="flex gap-3">
          <RefreshCw className="h-6 w-6 text-brand-600" aria-hidden />
          <div>
            <p className="font-medium">2. Data syncs automatically</p>
            <p className="text-sm text-slate-500">Calls, agents, and queues import in the background.</p>
          </div>
        </li>
        <li className="flex gap-3">
          <LineChart className="h-6 w-6 text-accent" aria-hidden />
          <div>
            <p className="font-medium">3. Go live on your dashboards</p>
            <p className="text-sm text-slate-500">Real-time and historical metrics at your fingertips.</p>
          </div>
        </li>
      </ol>
      <Link
        href="/admin/connectors"
        className="mt-8 inline-block rounded-lg bg-brand-600 px-6 py-3 font-medium text-white hover:bg-brand-700 focus-visible:ring-2 focus-visible:ring-brand-500"
        aria-label="Connect your first data source"
      >
        Connect Your First Data Source
      </Link>
    </GlassCard>
  );
}
