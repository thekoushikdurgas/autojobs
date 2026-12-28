"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, Eye, EyeOff, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Button, FieldLabel, Input, StatusBanner } from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim() || null,
          username: username.trim(),
          email: email.trim(),
          password,
        }),
      });
      toast.success("Account created! Welcome to InfraHireJobs.");
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create account.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-[var(--canvas)] px-4 py-12">
      <main className="w-full max-w-[430px]">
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

        <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-elevated)] p-6 sm:p-7">
          <div className="mb-5">
            <h2 className="text-base font-semibold text-[var(--ink)]">
              Create your account
            </h2>
            <p className="text-xs text-[var(--ink-muted)] mt-1">
              Get your own isolated resume profile, job match scores, tailoring runs, and alerts.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <FieldLabel htmlFor="register-fullname">Full name (optional)</FieldLabel>
              <Input
                id="register-fullname"
                type="text"
                autoFocus
                autoComplete="name"
                placeholder="Jane Doe"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="register-username">Username</FieldLabel>
              <Input
                id="register-username"
                type="text"
                required
                minLength={3}
                maxLength={32}
                autoComplete="username"
                placeholder="janedoe"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="register-email">Email</FieldLabel>
              <Input
                id="register-email"
                type="email"
                required
                autoComplete="email"
                placeholder="jane@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div>
              <FieldLabel htmlFor="register-password">Password</FieldLabel>
              <div className="relative">
                <Input
                  id="register-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  autoComplete="new-password"
                  placeholder="At least 8 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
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

            <div>
              <FieldLabel htmlFor="register-confirm-password">Confirm password</FieldLabel>
              <div className="relative">
                <Input
                  id="register-confirm-password"
                  type={showConfirmPassword ? "text" : "password"}
                  required
                  minLength={8}
                  autoComplete="new-password"
                  placeholder="Re-enter your password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="pr-11"
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword((v) => !v)}
                  aria-label={showConfirmPassword ? "Hide confirmation" : "Show confirmation"}
                  className="absolute right-1 top-1/2 -translate-y-1/2 min-w-[36px] min-h-[36px] flex items-center justify-center rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] cursor-pointer transition-colors"
                >
                  {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {error && (
              <StatusBanner id="register-error" tone="danger">
                {error}
              </StatusBanner>
            )}

            <Button
              type="submit"
              variant="primary"
              disabled={loading}
              className="w-full py-2.5 mt-1"
            >
              <UserPlus className="w-4 h-4" />
              {loading ? "Creating account..." : "Create account"}
            </Button>
          </form>

          <div className="mt-5 pt-4 border-t border-[var(--border)] text-center text-xs text-[var(--ink-muted)]">
            Already have an account?{" "}
            <Link
              href="/login"
              className="font-medium text-[var(--signal)] hover:underline"
            >
              Sign in
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
