"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { useTenantStore } from "@/stores/tenantStore";
import { apiClient } from "@/services/apiClient";
import {
  RealtimeSlaSettingsForm,
  type RealtimeSlaSettings,
} from "@/components/realtime/RealtimeSlaSettingsForm";
import { Card } from "@/components/ui/Card";
import { QueueSlaTargetsTable } from "@/components/admin/QueueSlaTargetsTable";

const TIMEZONE_OPTIONS = [
  "UTC",
  "Africa/Johannesburg",
  "Europe/London",
  "Europe/Paris",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Singapore",
  "Australia/Sydney",
];

type MeResponse = {
  tenant?: { timezone?: string; mfa_required?: boolean };
};

export default function AdminSettingsPage() {
  const tenant = useTenantStore((s) => s.tenant);
  const setTenant = useTenantStore((s) => s.setTenant);
  const [timezone, setTimezone] = useState(tenant?.timezone ?? "UTC");
  const [mfaRequired, setMfaRequired] = useState(false);
  const [savingTimezone, setSavingTimezone] = useState(false);
  const [savingMfa, setSavingMfa] = useState(false);
  const [savingSla, setSavingSla] = useState(false);

  const queryClient = useQueryClient();
  const { data: realtimeSla } = useQuery({
    queryKey: ["admin-realtime-sla-settings"],
    queryFn: async () => {
      const { data } = await apiClient.get<RealtimeSlaSettings>("/admin/tenant/realtime-settings");
      return data;
    },
  });

  const { data: me } = useQuery({
    queryKey: ["auth-me-admin-settings"],
    queryFn: async () => {
      const { data } = await apiClient.get<MeResponse>("/auth/me");
      return data;
    },
  });

  useEffect(() => {
    if (tenant?.timezone) setTimezone(tenant.timezone);
  }, [tenant?.timezone]);

  useEffect(() => {
    if (me?.tenant?.timezone) setTimezone(me.tenant.timezone);
    if (me?.tenant?.mfa_required != null) setMfaRequired(me.tenant.mfa_required);
  }, [me]);

  const saveTimezone = async () => {
    setSavingTimezone(true);
    try {
      const { data } = await apiClient.put("/admin/tenant/timezone", { timezone });
      const updated = data.timezone ?? timezone;
      if (tenant) {
        setTenant({ ...tenant, timezone: updated });
      }
      toast.success(`Timezone updated. Dashboard times now display in ${updated}.`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update timezone.");
    } finally {
      setSavingTimezone(false);
    }
  };

  const saveMfa = async (required: boolean) => {
    setSavingMfa(true);
    try {
      await apiClient.put("/admin/tenant/mfa", { mfa_required: required });
      setMfaRequired(required);
      toast.success(required ? "MFA is now required for all users." : "MFA is no longer required.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update MFA setting.");
    } finally {
      setSavingMfa(false);
    }
  };

  const saveRealtimeSla = async (values: RealtimeSlaSettings) => {
    setSavingSla(true);
    try {
      await apiClient.put("/admin/tenant/realtime-settings", values);
      await apiClient.get("/metrics/realtime?rebuild=true");
      await queryClient.invalidateQueries({ queryKey: ["service-level-methods"] });
      toast.success("Real-time service level settings saved.");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save real-time SLA settings.");
    } finally {
      setSavingSla(false);
    }
  };

  const slaInitial: RealtimeSlaSettings = {
    realtime_sla_percent: realtimeSla?.realtime_sla_percent ?? 80,
    realtime_sla_seconds: realtimeSla?.realtime_sla_seconds ?? 20,
    short_abandon_seconds: realtimeSla?.short_abandon_seconds ?? 10,
    service_level_method: realtimeSla?.service_level_method,
  };

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <h1 className="text-2xl font-bold">Platform Settings</h1>

      <Card>
        <h2 className="text-lg font-semibold">Timezone</h2>
        <p className="mt-1 text-sm text-slate-500">Current: {tenant?.timezone ?? timezone}</p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <div className="min-w-[240px] flex-1">
            <label htmlFor="timezone" className="text-sm font-medium">
              IANA timezone
            </label>
            <select
              id="timezone"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-2 text-sm dark:bg-slate-800"
            >
              {TIMEZONE_OPTIONS.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => void saveTimezone()}
            disabled={savingTimezone}
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm text-white disabled:opacity-60"
          >
            Save
          </button>
        </div>
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">Real-Time Service Level Settings</h2>
        <p className="mt-1 text-sm text-slate-500">
          Tenant defaults for new queues, achievement banner percent target, and short-abandon exclusion.
          Centre-wide live SLA uses each queue&apos;s target below (Formula A blended service level).
        </p>
        <div className="mt-4">
          <RealtimeSlaSettingsForm
            initial={slaInitial}
            saving={savingSla}
            onSave={saveRealtimeSla}
          />
        </div>
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">Queue SLA Targets</h2>
        <p className="mt-1 text-sm text-slate-500">
          Set answer-time target, achievement percent, and short-abandon threshold per inbound queue.
          Overrides are preserved when connectors sync. New queues inherit tenant defaults above.
        </p>
        <div className="mt-4">
          <QueueSlaTargetsTable
            defaultSlaSeconds={slaInitial.realtime_sla_seconds}
            defaultSlaPercent={slaInitial.realtime_sla_percent}
            defaultShortAbandon={slaInitial.short_abandon_seconds}
          />
        </div>
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">MFA Enforcement</h2>
        <label className="mt-4 flex cursor-pointer items-center gap-3">
          <input
            type="checkbox"
            checked={mfaRequired}
            disabled={savingMfa}
            onChange={(e) => void saveMfa(e.target.checked)}
            className="h-4 w-4 rounded border"
          />
          <span className="text-sm">Require MFA for all users</span>
        </label>
      </Card>
    </div>
  );
}
