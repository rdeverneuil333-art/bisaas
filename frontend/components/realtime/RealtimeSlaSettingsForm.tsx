"use client";

import { useEffect, useState } from "react";
import {
  DEFAULT_SERVICE_LEVEL_METHOD,
  SERVICE_LEVEL_METHODS,
  isServiceLevelMethod,
  serviceLevelOption,
  type ServiceLevelMethod,
} from "@/lib/serviceLevel";

export type RealtimeSlaSettings = {
  realtime_sla_seconds: number;
  realtime_sla_percent: number;
  short_abandon_seconds: number;
  /** Tenant default Service Level calculation. */
  service_level_method?: ServiceLevelMethod;
};

type Props = {
  initial: RealtimeSlaSettings;
  saving?: boolean;
  onSave: (values: RealtimeSlaSettings) => Promise<void>;
  showInfoBox?: boolean;
  submitLabel?: string;
};

export function RealtimeSlaSettingsForm({
  initial,
  saving = false,
  onSave,
  showInfoBox = true,
  submitLabel = "Save",
}: Props) {
  const [slaPercent, setSlaPercent] = useState(initial.realtime_sla_percent);
  const [slaSeconds, setSlaSeconds] = useState(initial.realtime_sla_seconds);
  const [shortAbandon, setShortAbandon] = useState(initial.short_abandon_seconds);
  const [slMethod, setSlMethod] = useState<ServiceLevelMethod>(
    initial.service_level_method ?? DEFAULT_SERVICE_LEVEL_METHOD
  );

  useEffect(() => {
    setSlaPercent(initial.realtime_sla_percent);
    setSlaSeconds(initial.realtime_sla_seconds);
    setShortAbandon(initial.short_abandon_seconds);
    setSlMethod(initial.service_level_method ?? DEFAULT_SERVICE_LEVEL_METHOD);
  }, [initial]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSave({
      realtime_sla_percent: slaPercent,
      realtime_sla_seconds: slaSeconds,
      short_abandon_seconds: shortAbandon,
      service_level_method: slMethod,
    });
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      <div>
        <label htmlFor="sla-percent" className="text-sm font-medium">
          SLA Target (%)
        </label>
        <p className="text-xs text-slate-500">
          Percentage of calls that must be answered within the time target
        </p>
        <input
          id="sla-percent"
          type="number"
          min={1}
          max={100}
          step={0.1}
          value={slaPercent}
          onChange={(e) => setSlaPercent(Number(e.target.value))}
          className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
        />
      </div>

      <div>
        <label htmlFor="sla-seconds" className="text-sm font-medium">
          Default SLA Time Target (seconds)
        </label>
        <p className="text-xs text-slate-500">
          Applied to new queues; each queue can override in Queue SLA Targets
        </p>
        <input
          id="sla-seconds"
          type="number"
          min={1}
          max={600}
          value={slaSeconds}
          onChange={(e) => setSlaSeconds(Number(e.target.value))}
          className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
        />
      </div>

      <div>
        <label htmlFor="short-abandon" className="text-sm font-medium">
          Short Abandon Threshold (seconds)
        </label>
        <p className="text-xs text-slate-500">
          Calls abandoned within this time are excluded from SLA and abandon rate calculations
        </p>
        <input
          id="short-abandon"
          type="number"
          min={1}
          max={60}
          value={shortAbandon}
          onChange={(e) => setShortAbandon(Number(e.target.value))}
          className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
        />
      </div>

      <div>
        <label htmlFor="sl-method" className="text-sm font-medium">
          Default Service Level calculation
        </label>
        <p className="text-xs text-slate-500">
          Used wherever a dashboard, report or viewer has not picked another calculation
        </p>
        <select
          id="sl-method"
          value={slMethod}
          onChange={(e) => {
            if (isServiceLevelMethod(e.target.value)) setSlMethod(e.target.value);
          }}
          className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
        >
          {SERVICE_LEVEL_METHODS.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>
      </div>

      {showInfoBox ? (
        <div className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-900 dark:bg-blue-900/30 dark:text-blue-100">
          <p>Service level = {serviceLevelOption(slMethod).formula}</p>
          <p className="mt-1">{serviceLevelOption(slMethod).note}</p>
        </div>
      ) : null}

      <button
        type="submit"
        disabled={saving}
        className="rounded-lg bg-brand-600 px-4 py-2 text-sm text-white disabled:opacity-60"
      >
        {saving ? "Saving…" : submitLabel}
      </button>
    </form>
  );
}
