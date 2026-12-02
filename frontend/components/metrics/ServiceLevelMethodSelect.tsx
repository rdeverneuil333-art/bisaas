"use client";

import { SERVICE_LEVEL_METHODS, isServiceLevelMethod, type ServiceLevelMethod } from "@/lib/serviceLevel";
import { useServiceLevelMethod } from "@/hooks/useServiceLevelMethod";

type ControlledProps = {
  /** Controlled use (a saved dashboard or report): null means "tenant default". */
  value: ServiceLevelMethod | null;
  onChange: (m: ServiceLevelMethod | null) => void;
  tenantDefault?: ServiceLevelMethod;
};

type Props = Partial<ControlledProps> & { className?: string; id?: string; compact?: boolean };

/**
 * Picks the Service Level calculation. Without ``value``/``onChange`` it sets this viewer's
 * own choice for live pages and analytics screens.
 */
export function ServiceLevelMethodSelect({ value, onChange, tenantDefault, className, id, compact }: Props) {
  const viewer = useServiceLevelMethod();
  const controlled = onChange !== undefined;
  const current = controlled ? value ?? null : viewer.override;
  const def = tenantDefault ?? viewer.tenantDefault;
  const defLabel = SERVICE_LEVEL_METHODS.find((m) => m.id === def)?.label ?? def;
  const shown = SERVICE_LEVEL_METHODS.find((m) => m.id === (current ?? def));
  const selectId = id ?? "service-level-method";

  return (
    <div className={className}>
      <label htmlFor={selectId} className={compact ? "sr-only" : "text-xs font-medium text-slate-500"}>
        Service Level calculation
      </label>
      <select
        id={selectId}
        value={current ?? ""}
        title={shown ? `${shown.formula}. ${shown.note}` : undefined}
        onChange={(e) => {
          const v = e.target.value;
          const next = isServiceLevelMethod(v) ? v : null;
          if (controlled) onChange?.(next);
          else viewer.setOverride(next);
        }}
        className="mt-1 w-full rounded border px-2 py-1 text-sm dark:bg-slate-800"
      >
        <option value="">Tenant default ({defLabel})</option>
        {SERVICE_LEVEL_METHODS.map((m) => (
          <option key={m.id} value={m.id}>
            {m.label}
          </option>
        ))}
      </select>
    </div>
  );
}
