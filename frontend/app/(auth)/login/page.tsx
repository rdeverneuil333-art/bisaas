"use client";

import { FormEvent, useEffect, useState, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthShell } from "@/components/auth/AuthShell";
import { useAuthStore } from "@/stores/authStore";
import { apiClient } from "@/services/apiClient";
import { Button } from "@/components/ui/Button";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const setTokens = useAuthStore((s) => s.setTokens);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (searchParams.get("reason") === "session_expired") {
      setError("Your session has expired. Please sign in again.");
    }
  }, [searchParams]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.includes("@")) {
      setError("Enter a valid email address");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    setLoading(true);
    try {
      const { data } = await apiClient.post("/auth/login", { email, password });
      if (data.mfa_required && data.pre_auth_token) {
        router.push(`/mfa-challenge?pre_auth_token=${encodeURIComponent(data.pre_auth_token)}`);
        return;
      }
      setTokens(data.access_token, data.refresh_token, data.user);
      const me = await apiClient.get("/auth/me");
      if (me.data.mfa_setup_required) {
        router.push("/mfa-setup");
      } else {
        router.push("/dashboard");
      }
    } catch {
      setError("Invalid credentials. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to continue to your dashboard">
      <form onSubmit={onSubmit} className="space-y-4">
        <div>
          <label htmlFor="email" className="text-sm font-medium text-slate-700 dark:text-slate-300">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="input-field mt-1.5"
            required
          />
        </div>
        <div>
          <label htmlFor="password" className="text-sm font-medium text-slate-700 dark:text-slate-300">
            Password
          </label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="input-field mt-1.5"
            required
          />
        </div>
        {error && (
          <p
            className="rounded-xl bg-critical-light px-3 py-2 text-sm text-critical-dark dark:bg-critical-dark/20 dark:text-critical-light"
            role="alert"
          >
            {error}
          </p>
        )}
        <Button type="submit" disabled={loading} className="w-full">
          {loading ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <div className="mt-5 grid gap-2">
        <a href={`${API}/auth/oauth/google`} className="btn-secondary w-full text-center no-underline">
          Continue with Google
        </a>
        <a href={`${API}/auth/oauth/microsoft`} className="btn-secondary w-full text-center no-underline">
          Continue with Microsoft
        </a>
      </div>

      <p className="mt-5 text-center text-sm">
        <Link href="/forgot-password" className="font-medium text-brand-600 hover:text-brand-700 dark:text-accent">
          Forgot password?
        </Link>
      </p>
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-mesh-light dark:bg-brand-950">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
