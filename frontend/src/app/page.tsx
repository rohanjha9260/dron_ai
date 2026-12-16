"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Brain,
  BrainCircuit,
  CheckCircle2,
  Compass,
  GraduationCap,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  TrendingUp,
} from "lucide-react";
import { api } from "@/lib/api";
import { useTheme } from "@/lib/theme";

export default function HomePage() {
  const { dark, toggleTheme } = useTheme();
  const health = useQuery({
    queryKey: ["api-health"],
    queryFn: api.health,
    retry: false,
  });

  const features = [
    {
      title: "Placement Readiness ML",
      description:
        "XGBoost inference over your 13-dimensional academic, coding, and project vector with SHAP driver explanations.",
      icon: BrainCircuit,
    },
    {
      title: "Career Cosine Matching",
      description:
        "Compare your skill profile against 7 curated engineering roles and pinpoint exact skill gaps.",
      icon: Compass,
    },
    {
      title: "Academic Trajectory & Forecast",
      description:
        "Track semester CGPA, attendance, and backlogs alongside RandomForest performance forecasting.",
      icon: GraduationCap,
    },
    {
      title: "Resilient Developer Telemetry",
      description:
        "Asynchronous GitHub and LeetCode sync with explicit available, stale, and unavailable states.",
      icon: ShieldCheck,
    },
  ];

  return (
    <div className="min-h-screen bg-gradient-to-b from-emerald-50/70 via-white to-white text-slate-900">
      <header className="sticky top-0 z-30 w-full border-b border-emerald-100 bg-white/90 backdrop-blur px-[10%] py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="h-9 w-9 rounded-xl bg-emerald-600 flex items-center justify-center text-white shadow-sm">
            <Brain className="h-5 w-5" />
          </span>
          <div>
            <div className="text-base font-bold leading-tight text-slate-900">
              Dron <span className="text-emerald-600">AI</span>
            </div>
            <div className="text-[9px] tracking-[0.16em] uppercase text-slate-500">
              Career Intelligence
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            className="p-2 rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 transition-colors"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-800">
            <CheckCircle2
              className={`h-3.5 w-3.5 ${health.isSuccess ? "text-emerald-600" : "text-amber-500"}`}
            />
            {health.isSuccess ? "API Online" : health.isLoading ? "Checking API..." : "API Offline"}
          </span>
          <Link
            href="/login"
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5"
          >
            Sign in
          </Link>
        </div>
      </header>

      <main className="w-full px-[10%] py-10 sm:py-16">
        {/* Hero Split */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 animate-fade-up">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-widest text-emerald-700 bg-emerald-100/70 border border-emerald-200 px-3 py-1 rounded-full mb-4">
              <Sparkles className="h-3.5 w-3.5" />
              Student Career &amp; Placement Intelligence
            </span>
            <h1 className="text-3xl sm:text-4xl md:text-5xl font-extrabold tracking-tight text-slate-900 leading-tight">
              Quantify your placement readiness and close skill gaps with{" "}
              <span className="text-emerald-600">explainable ML.</span>
            </h1>
            <p className="mt-4 sm:mt-5 text-base sm:text-lg text-slate-600 leading-relaxed max-w-2xl">
              Dron-AI unifies your academic records, GitHub commits, LeetCode problem solving, and
              mock interview practice into a single actionable roadmap.
            </p>

            <div className="mt-7 sm:mt-8 flex flex-col sm:flex-row gap-3">
              <Link
                href="/dashboard"
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5"
              >
                Open Dashboard <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/login"
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-sm font-semibold text-emerald-900 transition-all duration-200 hover:-translate-y-0.5"
              >
                Create Student Account
              </Link>
            </div>

            <div className="mt-8 flex flex-wrap gap-3 text-xs font-medium text-slate-600">
              <span className="px-3 py-1.5 rounded-lg bg-white border border-emerald-100 shadow-xs">
                13-D Feature Vector
              </span>
              <span className="px-3 py-1.5 rounded-lg bg-white border border-emerald-100 shadow-xs">
                7 Engineering Roadmaps
              </span>
              <span className="px-3 py-1.5 rounded-lg bg-white border border-emerald-100 shadow-xs">
                SHAP Explainability
              </span>
            </div>
          </div>

          {/* Floating Interactive-Style Preview Card */}
          <div className="lg:col-span-5 animate-float-slow">
            <div className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-xl">
              <div className="flex items-center justify-between mb-4">
                <span className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
                  Live Readiness Preview
                </span>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-0.5 rounded-full border border-emerald-200">
                  <TrendingUp className="h-3.5 w-3.5" /> XGBoost
                </span>
              </div>
              <div className="text-4xl font-extrabold text-slate-900">86.4%</div>
              <p className="text-xs text-slate-500 mt-1">Predicted Placement Readiness</p>

              <div className="mt-5 space-y-3">
                <div>
                  <div className="flex justify-between text-xs font-medium text-slate-700 mb-1">
                    <span>DSA &amp; Problem Solving</span>
                    <span className="text-emerald-700">88%</span>
                  </div>
                  <div className="h-2 rounded-full bg-emerald-100 overflow-hidden">
                    <div className="h-full w-[88%] rounded-full bg-emerald-600 transition-all duration-700" />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-xs font-medium text-slate-700 mb-1">
                    <span>AI / ML &amp; Projects</span>
                    <span className="text-emerald-700">82%</span>
                  </div>
                  <div className="h-2 rounded-full bg-emerald-100 overflow-hidden">
                    <div className="h-full w-[82%] rounded-full bg-emerald-500 transition-all duration-700" />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-xs font-medium text-slate-700 mb-1">
                    <span>Academic Consistency</span>
                    <span className="text-emerald-700">91%</span>
                  </div>
                  <div className="h-2 rounded-full bg-emerald-100 overflow-hidden">
                    <div className="h-full w-[91%] rounded-full bg-emerald-600 transition-all duration-700" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Bento Feature Cards */}
        <section className="mt-14 sm:mt-16 grid grid-cols-1 md:grid-cols-2 gap-5">
          {features.map((feature, idx) => {
            const Icon = feature.icon;
            return (
              <div
                key={feature.title}
                style={{ animationDelay: `${idx * 80}ms` }}
                className="group animate-fade-up rounded-2xl border border-emerald-100 bg-white p-6 shadow-sm transition-all duration-300 hover:-translate-y-1 hover:shadow-lg hover:border-emerald-300"
              >
                <div className="h-10 w-10 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center mb-4 transition-transform duration-300 group-hover:scale-110 group-hover:bg-emerald-600 group-hover:text-white">
                  <Icon className="h-5 w-5 text-emerald-700 group-hover:text-white transition-colors" />
                </div>
                <h2 className="text-lg font-semibold text-slate-900">{feature.title}</h2>
                <p className="mt-2 text-sm text-slate-600 leading-relaxed">{feature.description}</p>
              </div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
