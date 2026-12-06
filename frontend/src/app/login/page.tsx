"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { z } from "zod";
import { BookOpen, GitBranch } from "lucide-react";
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
    <div className="min-h-screen bg-gradient-to-br from-emerald-50 via-white to-emerald-50/60 text-slate-900 flex items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-2 rounded-2xl border border-emerald-200 bg-white overflow-hidden shadow-xl">
        <div className="p-6 sm:p-8 bg-gradient-to-br from-emerald-100/80 via-emerald-50 to-white border-b md:border-b-0 md:border-r border-emerald-200 flex flex-col justify-between">
          <div>
            <Link
              href="/"
              className="inline-flex items-center gap-2 text-emerald-700 font-semibold"
            >
              <BookOpen className="h-5 w-5" />
              <span>Dron-AI Notebook</span>
            </Link>
            <h1 className="mt-6 text-2xl font-bold text-slate-900">
              {mode === "login" ? "Welcome back, Scholar" : "Start Your Career Ledger"}
            </h1>
            <p className="mt-3 text-sm text-slate-600 leading-relaxed">
              Authenticated via HttpOnly cookies and CSRF protection. Your academic, coding, and ML
              insights stay synced across sessions.
            </p>
          </div>
          <div className="mt-8 space-y-3">
            <div className="flex rounded-lg bg-white p-1 border border-emerald-200">
              <button
                type="button"
                disabled={submitting}
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
                className={`flex-1 py-2 text-sm rounded-md font-medium transition-colors disabled:opacity-50 ${
                  mode === "login"
                    ? "bg-emerald-600 text-white"
                    : "text-slate-600 hover:text-emerald-800"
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
                className={`flex-1 py-2 text-sm rounded-md font-medium transition-colors disabled:opacity-50 ${
                  mode === "register"
                    ? "bg-emerald-600 text-white"
                    : "text-slate-600 hover:text-emerald-800"
                }`}
              >
                Register
              </button>
            </div>
          </div>
        </div>

        <div className="p-6 sm:p-8 bg-white">
          <h2 className="text-lg font-semibold text-slate-900 mb-4">
            {mode === "login" ? "Sign in to your account" : "Create student account"}
          </h2>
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
              className="w-full py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white transition-colors"
            >
              {submitting ? "Submitting..." : mode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>

          <div className="mt-5 pt-5 border-t border-slate-200">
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
  );
}
