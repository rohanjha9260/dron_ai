"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { z } from "zod";
import {
  BarChart3,
  BookOpen,
  Brain,
  Compass,
  Eye,
  EyeOff,
  GitBranch,
  Lock,
  Mail,
  Moon,
  Sun,
  Target,
  User,
} from "lucide-react";
import { API_BASE_URL, api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { useTheme } from "@/lib/theme";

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

const FEATURES = [
  { label: "Academic Prediction", icon: BarChart3 },
  { label: "Placement Readiness", icon: Target },
  { label: "Career Recommendation", icon: Compass },
  { label: "Personalized Roadmap", icon: BookOpen },
];

export default function LoginPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);
  const { dark, toggleTheme } = useTheme();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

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
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-gradient-to-br from-emerald-50 via-white to-emerald-100/60 text-slate-900">
      {/* Left Hero Panel */}
      <aside className="hidden lg:flex lg:col-span-5 flex-col justify-between bg-gradient-to-b from-[#063B23] via-[#084629] to-[#0B5532] text-white p-10 xl:p-12">
        <div>
          <Link href="/" className="inline-flex items-center gap-3">
            <span className="h-10 w-10 rounded-xl bg-emerald-400 flex items-center justify-center shadow-sm">
              <Brain className="h-5 w-5 text-emerald-950" />
            </span>
            <div>
              <div className="text-lg font-bold leading-tight">
                Dron <span className="text-emerald-400">AI</span>
              </div>
              <div className="text-[10px] tracking-[0.18em] uppercase text-emerald-200/80">
                Career Intelligence
              </div>
            </div>
          </Link>

          <h1 className="mt-12 text-4xl font-extrabold leading-tight tracking-tight">
            Your
            <br />
            Career Journey
            <br />
            in <span className="text-emerald-400">One Place</span>
          </h1>
          <p className="mt-4 text-sm text-emerald-100/85 max-w-xs leading-relaxed">
            AI-powered career guidance for engineering students.
          </p>

          <ul className="mt-8 space-y-4">
            {FEATURES.map(({ label, icon: Icon }) => (
              <li key={label} className="flex items-center gap-3.5 text-sm font-medium text-emerald-50">
                <span className="h-8 w-8 rounded-lg bg-emerald-400/15 border border-emerald-400/30 flex items-center justify-center text-emerald-300">
                  <Icon className="h-4 w-4" />
                </span>
                <span>{label}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-emerald-200/70">Dron-AI Student Career Intelligence</p>
      </aside>

      {/* Right Auth Card Panel */}
      <main className="lg:col-span-7 relative flex items-center justify-center px-4 py-10 sm:px-8">
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
          className="absolute top-4 right-4 p-2 rounded-lg border border-emerald-200 bg-white text-emerald-800 hover:bg-emerald-100 transition-colors"
        >
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
        <div className="w-full max-w-md rounded-2xl bg-white p-7 sm:p-9 shadow-xl border border-emerald-100">
          <div className="flex flex-col items-center text-center mb-6">
            <Link href="/" className="inline-flex items-center gap-2.5 mb-4">
              <span className="h-9 w-9 rounded-xl bg-emerald-600 flex items-center justify-center text-white shadow-sm">
                <Brain className="h-5 w-5" />
              </span>
              <div className="text-left">
                <div className="text-base font-bold leading-tight text-slate-900">
                  Dron <span className="text-emerald-600">AI</span>
                </div>
                <div className="text-[9px] tracking-[0.16em] uppercase text-slate-500">
                  Career Intelligence
                </div>
              </div>
            </Link>

            <h2 className="text-2xl font-bold text-slate-900">
              {mode === "login" ? "Welcome Back" : "Create student account"}
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {mode === "login"
                ? "Login to your Dron AI account"
                : "Start your Dron AI career profile"}
            </p>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
            >
              {error}
            </div>
          )}

          <div className="flex rounded-xl bg-emerald-50 p-1 border border-emerald-200 mb-5">
            <button
              type="button"
              disabled={submitting}
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 py-1.5 text-xs rounded-lg font-semibold transition-all disabled:opacity-50 ${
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
              className={`flex-1 py-1.5 text-xs rounded-lg font-semibold transition-all disabled:opacity-50 ${
                mode === "register"
                  ? "bg-emerald-600 text-white shadow-sm"
                  : "text-slate-700 hover:text-emerald-900"
              }`}
            >
              Register
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label htmlFor="full-name" className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      id="full-name"
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Rohan Jha"
                      className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="cohort-year" className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Cohort Year
                    </label>
                    <input
                      id="cohort-year"
                      type="number"
                      min={1990}
                      max={2100}
                      value={cohortYear}
                      onChange={(e) => setCohortYear(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    />
                  </div>
                  <div>
                    <label htmlFor="academic-branch" className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Branch
                    </label>
                    <input
                      id="academic-branch"
                      type="text"
                      value={branch}
                      onChange={(e) => setBranch(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label htmlFor="email-input" className="block text-xs font-semibold text-slate-700 mb-1.5">
                Email
              </label>
              <div className="relative">
                <Mail className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="email-input"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="student@university.edu"
                  className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
            </div>

            <div>
              <label htmlFor="password-input" className="block text-xs font-semibold text-slate-700 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="password-input"
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-10 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              aria-label={mode === "login" ? "Sign In" : "Create Account"}
              className="w-full py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-semibold text-white transition-colors shadow-sm"
            >
              {submitting
                ? "Please wait..."
                : mode === "login"
                  ? "Login →"
                  : "Create Account →"}
            </button>
          </form>

          <p className="mt-5 text-center text-xs text-slate-600">
            {mode === "login" ? "Don't have an account? " : "Already have an account? "}
            <button
              type="button"
              disabled={submitting}
              onClick={() => {
                setMode(mode === "login" ? "register" : "login");
                setError(null);
              }}
              className="font-semibold text-emerald-600 hover:text-emerald-700 underline disabled:opacity-50"
            >
              {mode === "login" ? "Sign Up" : "Sign In"}
            </button>
          </p>

          <div className="mt-5 pt-4 border-t border-emerald-100">
            <a
              href={`${API_BASE_URL}/auth/github/login`}
              className="w-full inline-flex items-center justify-center gap-2 py-2 rounded-lg border border-emerald-200 bg-emerald-50/70 hover:bg-emerald-100 text-xs font-medium text-emerald-900"
            >
              <GitBranch className="h-4 w-4" />
              Continue with GitHub OAuth
            </a>
          </div>
        </div>
      </main>
    </div>
  );
}
