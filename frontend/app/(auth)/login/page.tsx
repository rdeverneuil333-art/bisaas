"use client";

import { FormEvent, useEffect, useState, Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { BarChart3, Shield } from "lucide-react";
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
    <div className="flex min-h-screen">
      <div className="relative hidden w-1/2 overflow-hidden bg-sidebar-gradient lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div className="absolute inset-0 bg-mesh-dark opacity-60" aria-hidden />
        <div className="relative">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white/10">
            <BarChart3 className="h-6 w-6 text-white" />
          </div>
          <h1 className="font-display mt-8 text-4xl font-semibold tracking-tight text-white">
            Contact centre intelligence, unified.
          </h1>
          <p className="mt-4 max-w-md text-lg text-slate-300">
            Real-time operations, agent performance, and customer experience — in one modern analytics workspace.
          </p>
        </div>
        <div className="relative flex items-center gap-2 text-sm text-slate-400">
          <Shield className="h-4 w-4" />
          Enterprise-grade security with MFA support
        </div>
      </div>

      <div className="flex flex-1 items-center justify-center bg-mesh-light px-6 py-12 dark:bg-brand-950">
        <div className="w-full max-w-md animate-slide-up">
          <div className="mb-8 lg:hidden">
            <p className="font-display text-2xl font-semibold text-brand-600 dark:text-white">CCaaS Analytics</p>
            <p className="text-sm text-slate-500">Sign in to your contact centre</p>
          </div>

          <div className="card card-padding shadow-card">
            <div className="mb-6 hidden lg:block">
              <h2 className="font-display text-xl font-semibold text-slate-900 dark:text-white">Welcome back</h2>
              <p className="mt-1 text-sm text-slate-500">Sign in to continue to your dashboard</p>
            </div>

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
                <p className="rounded-xl bg-critical-light px-3 py-2 text-sm text-critical-dark dark:bg-critical-dark/20 dark:text-critical-light" role="alert">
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
          </div>
        </div>
      </div>
    </div>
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
