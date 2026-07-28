"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { AuthError, AuthShell, AuthSuccess } from "@/components/auth/AuthShell";
import { Button } from "@/components/ui/Button";
import { apiClient } from "@/services/apiClient";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.includes("@")) {
      setError("Enter a valid email address");
      return;
    }
    setLoading(true);
    try {
      await apiClient.post("/auth/forgot-password", { email });
      setSent(true);
    } catch {
      setError("Could not send reset email. Try again later.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="We'll email you a secure link and reset code"
      heroTitle="Account recovery, made simple."
      heroDescription="Request a password reset link and get back to your dashboards in minutes."
      heroBadge="Reset links expire for your security"
    >
      {sent ? (
        <div className="space-y-4">
          <AuthSuccess message="Check your email. Click the link or use the code to reset your password." />
          <Link
            href={email ? `/reset-password?email=${encodeURIComponent(email)}` : "/reset-password"}
            className="btn-secondary block w-full text-center no-underline"
          >
            Enter reset code
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="text-sm font-medium text-slate-700 dark:text-slate-300">
              Email address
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
          {error && <AuthError message={error} />}
          <Button type="submit" disabled={loading} className="w-full">
            {loading ? "Sending…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
