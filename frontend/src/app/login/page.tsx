"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { z } from "zod";
import { BookOpen, GitBranch, Sparkles } from "lucide-react";
import { API_BASE_URL, api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  cohort_year: z.coerce.number().int().min(1990).max(2100).optional(),
  academic_branch: z.string().max(100).optional(),
});

export default function LoginPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [cohortYear, setCohortYear] = useState("2026");
  const [branch, setBranch] = useState("Computer Science");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        const parsed = loginSchema.safeParse({ email, password });
        if (!parsed.success) {
          setError(parsed.error.issues[0]?.message ?? "Invalid credentials");
          return;
        }
        const res = await api.login(parsed.data.email, parsed.data.password);
        setUser(res.user);
      } else {
        const parsed = registerSchema.safeParse({
          full_name: fullName,
          email,
          password,
          cohort_year: cohortYear ? Number(cohortYear) : undefined,
          academic_branch: branch || undefined,
        });
        if (!parsed.success) {
          setError(parsed.error.issues[0]?.message ?? "Invalid registration details");
          return;
        }
        const res = await api.register(parsed.data);
        setUser(res.user);
      }
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-emerald-50 via-white to-emerald-100/50 text-slate-900 flex items-center justify-center px-[5%] py-8">
      {/* Outer Book Cover Frame */}
      <div className="w-full max-w-5xl rounded-3xl bg-emerald-900/10 p-2 sm:p-3 shadow-2xl border border-emerald-200">
        {/* Open Two-Page Book Spread */}
        <div className="relative grid grid-cols-1 md:grid-cols-2 rounded-2xl bg-white overflow-hidden border border-emerald-200">
          {/* Center Book Spine Shadow (Desktop) */}
          <div
            aria-hidden="true"
            className="hidden md:block pointer-events-none absolute inset-y-0 left-1/2 -translate-x-1/2 w-8 bg-gradient-to-r from-transparent via-emerald-950/10 to-transparent z-10"
          />

          {/* Left Book Page: Embossed Crest, Ledger Intro & Bookmark Tabs */}
          <div className="relative p-6 sm:p-10 bg-gradient-to-br from-emerald-50/90 via-white to-emerald-50/40 border-b md:border-b-0 md:border-r border-emerald-200 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between">
                <Link
                  href="/"
                  className="inline-flex items-center gap-2 text-emerald-800 font-semibold"
                >
                  <span className="h-8 w-8 rounded-lg bg-emerald-100 border border-emerald-300 flex items-center justify-center">
                    <BookOpen className="h-4 w-4 text-emerald-700" />
                  </span>
                  <span>Dron-AI</span>
                </Link>
                <span className="inline-flex items-center gap-1 text-[11px] font-mono uppercase tracking-wider text-emerald-700 bg-emerald-100/80 px-2.5 py-0.5 rounded-full">
                  <Sparkles className="h-3 w-3" /> Career Ledger
                </span>
              </div>

              <div className="mt-8 rounded-xl border border-emerald-200/80 bg-white/80 p-5 shadow-sm">
                <p className="text-xs font-mono uppercase tracking-widest text-emerald-700">
                  {mode === "login" ? "Chapter I · Return" : "Chapter II · Enrollment"}
                </p>
                <h1 className="mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
                  {mode === "login" ? "Welcome back, Scholar" : "Start Your Career Ledger"}
                </h1>
                <p className="mt-3 text-sm text-slate-600 leading-relaxed">
                  Open your personalized placement notebook. Your academic records, GitHub
                  telemetry, and ML readiness scores stay synced via HttpOnly cookies.
                </p>
              </div>
            </div>

            <div className="mt-8 space-y-4">
              <div className="flex rounded-xl bg-emerald-100/70 p-1 border border-emerald-200">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className={`flex-1 py-2 text-sm rounded-lg font-medium transition-all disabled:opacity-50 ${
                    mode === "login"
                      ? "bg-emerald-600 text-white shadow-sm"
                      : "text-slate-700 hover:text-emerald-900"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className={`flex-1 py-2 text-sm rounded-lg font-medium transition-all disabled:opacity-50 ${
                    mode === "register"
                      ? "bg-emerald-600 text-white shadow-sm"
                      : "text-slate-700 hover:text-emerald-900"
                  }`}
                >
                  Register
                </button>
              </div>
              <p className="text-[11px] font-mono text-slate-400">Page 01 · Dron-AI Edition</p>
            </div>
          </div>

          {/* Right Book Page: Active Auth Form */}
          <div className="p-6 sm:p-10 bg-white flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-5">
                <h2 className="text-lg font-semibold text-slate-900">
                  {mode === "login" ? "Sign in to your account" : "Create student account"}
                </h2>
                <span className="text-[11px] font-mono text-slate-400">Page 02</span>
              </div>

              {error && (
                <div
                  role="alert"
                  className="mb-4 rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700"
                >
                  {error}
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                {mode === "register" && (
                  <>
                    <div>
                      <label
                        htmlFor="login-full-name"
                        className="block text-xs font-medium text-slate-700 mb-1"
                      >
                        Full Name
                      </label>
                      <input
                        id="login-full-name"
                        type="text"
                        required
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Aarav Sharma"
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none"
                      />
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label
                          htmlFor="login-cohort"
                          className="block text-xs font-medium text-slate-700 mb-1"
                        >
                          Cohort
                        </label>
                        <input
                          id="login-cohort"
                          type="number"
                          value={cohortYear}
                          onChange={(e) => setCohortYear(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="login-branch"
                          className="block text-xs font-medium text-slate-700 mb-1"
                        >
                          Branch
                        </label>
                        <input
                          id="login-branch"
                          type="text"
                          value={branch}
                          onChange={(e) => setBranch(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none"
                        />
                      </div>
                    </div>
                  </>
                )}

                <div>
                  <label
                    htmlFor="login-email"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Email
                  </label>
                  <input
                    id="login-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="student@university.edu"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="login-password"
                    className="block text-xs font-medium text-slate-700 mb-1"
                  >
                    Password
                  </label>
                  <input
                    id="login-password"
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white shadow-sm transition-colors"
                >
                  {submitting ? "Submitting..." : mode === "login" ? "Sign In" : "Create Account"}
                </button>
              </form>
            </div>

            <div className="mt-6 pt-5 border-t border-emerald-100">
              <a
                href={`${API_BASE_URL}/auth/github/login`}
                className="w-full inline-flex items-center justify-center gap-2 py-2 rounded-lg border border-emerald-200 bg-emerald-50/70 hover:bg-emerald-100 text-sm text-emerald-900"
              >
                <GitBranch className="h-4 w-4" />
                Continue with GitHub OAuth
              </a>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
