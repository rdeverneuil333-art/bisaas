"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { useUiStore } from "@/stores/uiStore";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { ErrorCard } from "@/components/ui/ErrorCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { apiClient } from "@/services/apiClient";

type MeResponse = {
  user: {
    mfa_enabled: boolean;
    mfa_verified_at: string | null;
  };
};

export default function SettingsPage() {
  const router = useRouter();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [disableOpen, setDisableOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const {
    data,
    refetch,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["auth-me-settings"],
    queryFn: async () => {
      const { data: res } = await apiClient.get<MeResponse>("/auth/me");
      return res;
    },
  });

  const { data: appVersion, isLoading: versionLoading } = useQuery({
    queryKey: ["app-version"],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ version: string; name: string }>("/version");
      return res;
    },
  });

  useEffect(() => setPageTitle("Account Settings"), [setPageTitle]);

  const mfaEnabled = data?.user.mfa_enabled ?? false;
  const verifiedAt = data?.user.mfa_verified_at
    ? new Date(data.user.mfa_verified_at).toLocaleString()
    : null;

  const disableMfa = async () => {
    setSubmitting(true);
    try {
      await apiClient.post("/auth/mfa/disable", { password, code });
      toast.success("MFA disabled");
      setDisableOpen(false);
      setPassword("");
      setCode("");
      void refetch();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not disable MFA.");
    } finally {
      setSubmitting(false);
    }
  };

  if (isError) {
    return (
      <div className="mx-auto max-w-2xl">
        <ErrorCard
          message={error instanceof Error ? error.message : "Could not load account settings."}
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Card>
        <h2 className="text-lg font-semibold">Two-Factor Authentication</h2>
        {isLoading ? (
          <div className="mt-4 space-y-3" aria-busy="true">
            <Skeleton className="h-4 w-full max-w-md" />
            <Skeleton className="h-10 w-56" />
          </div>
        ) : !mfaEnabled ? (
          <div className="mt-4 space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Two-factor authentication is not enabled on your account.
            </p>
            <Button type="button" onClick={() => router.push("/mfa-setup")}>
              Enable Two-Factor Authentication
            </Button>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">Two-factor authentication is enabled.</p>
            {verifiedAt ? (
              <p className="text-sm text-slate-500">Verified on {verifiedAt}</p>
            ) : null}
            <Button type="button" variant="danger" onClick={() => setDisableOpen(true)}>
              Disable Two-Factor Authentication
            </Button>
          </div>
        )}
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">Application</h2>
        {versionLoading ? (
          <Skeleton className="mt-2 h-4 w-48" />
        ) : (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
            {appVersion?.name ?? "CCPulse"} version{" "}
            <span className="font-medium text-slate-900 dark:text-white">{appVersion?.version ?? "—"}</span>
          </p>
        )}
      </Card>

      <Modal
        open={disableOpen}
        onClose={() => setDisableOpen(false)}
        title="Disable Two-Factor Authentication"
        description="Enter your password and current authenticator code."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDisableOpen(false)} disabled={submitting}>
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={() => void disableMfa()}
              disabled={submitting || !password || code.length !== 6}
            >
              {submitting ? "Disabling…" : "Confirm"}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <label className="block text-sm">
            <span className="font-medium text-slate-700 dark:text-slate-300">Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password"
              className="input-field mt-1.5"
              aria-label="Password"
            />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-slate-700 dark:text-slate-300">Authenticator code</span>
            <input
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="6-digit code"
              className="input-field mt-1.5 tracking-widest"
              aria-label="Authenticator code"
            />
          </label>
        </div>
      </Modal>
    </div>
  );
}
