"use client";



import { FormEvent, Suspense, useEffect, useState } from "react";

import Link from "next/link";

import { useRouter, useSearchParams } from "next/navigation";

import { useAuthStore } from "@/stores/authStore";

import { apiClient } from "@/services/apiClient";



const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";



function LoginForm() {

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

    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 dark:bg-slate-950">

      <div className="w-full max-w-md rounded-xl border bg-white p-8 shadow-lg dark:bg-slate-900">

        <div className="mb-6 text-center">

          <p className="text-lg font-bold text-brand-600">CCaaS Analytics</p>

          <p className="text-sm text-slate-500">Sign in to your contact centre</p>

        </div>

        <form onSubmit={onSubmit} className="space-y-4">

          <div>

            <label htmlFor="email" className="text-sm font-medium">

              Email

            </label>

            <input

              id="email"

              type="email"

              autoComplete="email"

              value={email}

              onChange={(e) => setEmail(e.target.value)}

              className="mt-1 w-full rounded-md border px-3 py-2 dark:bg-slate-800"

              required

              aria-label="Email address"

            />

          </div>

          <div>

            <label htmlFor="password" className="text-sm font-medium">

              Password

            </label>

            <input

              id="password"

              type="password"

              autoComplete="current-password"

              value={password}

              onChange={(e) => setPassword(e.target.value)}

              className="mt-1 w-full rounded-md border px-3 py-2 dark:bg-slate-800"

              required

              aria-label="Password"

            />

          </div>

          {error && (

            <p className="text-sm text-critical" role="alert">

              {error}

            </p>

          )}

          <button

            type="submit"

            disabled={loading}

            className="w-full rounded-md bg-brand-600 py-2 text-white hover:bg-brand-700 disabled:opacity-60 focus-visible:ring-2"

          >

            {loading ? "Signing in…" : "Sign in"}

          </button>

        </form>

        <div className="mt-4 grid gap-2">

          <a

            href={`${API}/auth/oauth/google`}

            className="rounded-md border py-2 text-center text-sm hover:bg-slate-50 dark:hover:bg-slate-800"

            aria-label="Sign in with Google"

          >

            Sign in with Google

          </a>

          <a

            href={`${API}/auth/oauth/microsoft`}

            className="rounded-md border py-2 text-center text-sm hover:bg-slate-50 dark:hover:bg-slate-800"

            aria-label="Sign in with Microsoft"

          >

            Sign in with Microsoft

          </a>

        </div>

        <p className="mt-4 text-center text-sm">

          <Link href="/forgot-password" className="text-brand-600 hover:underline">

            Forgot password?

          </Link>

        </p>

      </div>

    </div>

  );

}

// useSearchParams() requires a Suspense boundary for static prerendering.
export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
