"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Eye, EyeOff, Lock } from "lucide-react";
import { toast } from "sonner";
import { Button, FieldLabel, Input, StatusBanner } from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!authLoading && user) {
      router.replace("/dashboard");
    }
  }, [authLoading, user, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      toast.success("Signed in to InfraHireJobs.");
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid username/email or password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-[var(--canvas)] px-4 py-12">
      <main className="w-full max-w-[410px]">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] mb-5 transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to InfraHireJobs
        </Link>

        <div className="flex items-center gap-3 mb-7">
          <Image
            src="/logo.png"
            alt="InfraHireJobs logo"
            width={40}
            height={40}
            className="w-10 h-10 rounded-[var(--radius-md)] object-cover shadow-[var(--shadow-xs)] shrink-0"
          />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold tracking-[-0.02em] text-[var(--ink)] leading-tight">
              InfraHireJobs
            </h1>
            <p className="text-xs text-[var(--ink-muted)] mt-0.5">
              24/7 career monitoring and explainable resume matching
            </p>
          </div>
        </div>

        <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-elevated)] p-6 sm:p-7">
          <div className="mb-5">
            <h2 className="text-base font-semibold text-[var(--ink)]">
              Sign in to your desk
            </h2>
            <p className="text-xs text-[var(--ink-muted)] mt-1">
              Access shared job feeds with your personal resume, matches, and alerts.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <FieldLabel htmlFor="login-username">Username or email</FieldLabel>
              <Input
                id="login-username"
                type="text"
                required
                autoFocus
                autoComplete="username"
                placeholder="you@example.com or username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                aria-describedby={error ? "login-error" : undefined}
              />
            </div>

            <div>
              <div className="flex items-center justify-between gap-2">
                <FieldLabel htmlFor="login-password">Password</FieldLabel>
                <span
                  className="text-[11px] text-[var(--ink-muted)]"
                  title="Contact your workspace administrator to reset your password"
                >
                  Reset via admin
                </span>
              </div>
              <div className="relative">
                <Input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  aria-describedby={error ? "login-error" : undefined}
                  className="pr-11"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-1 top-1/2 -translate-y-1/2 min-w-[36px] min-h-[36px] flex items-center justify-center rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] cursor-pointer transition-colors"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <StatusBanner id="login-error" tone="danger">
                {error}
              </StatusBanner>
            )}

            <Button
              type="submit"
              variant="primary"
              disabled={loading}
              className="w-full py-2.5 mt-1"
            >
              <Lock className="w-4 h-4" />
              {loading ? "Signing in..." : "Sign in"}
            </Button>
          </form>

          <div className="mt-5 pt-4 border-t border-[var(--border)] text-center text-xs text-[var(--ink-muted)]">
            New to InfraHireJobs?{" "}
            <Link
              href="/register"
              className="font-medium text-[var(--signal)] hover:underline"
            >
              Create an account
            </Link>
          </div>
        </div>

        <p className="text-center text-xs text-[var(--ink-muted)] mt-5">
          Session cookies are HTTP-only and verified against your backend.
        </p>
      </main>
    </div>
  );
}
