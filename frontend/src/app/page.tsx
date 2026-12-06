"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BrainCircuit,
  CheckCircle2,
  Compass,
  GraduationCap,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/lib/api";

export default function HomePage() {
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
      <header className="border-b border-emerald-100 bg-white/90 backdrop-blur px-4 sm:px-6 py-4 max-w-6xl mx-auto flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="h-8 w-8 rounded-lg bg-emerald-100 border border-emerald-300 flex items-center justify-center font-bold text-emerald-700">
            D
          </span>
          <span className="font-semibold tracking-tight text-slate-900">Dron-AI</span>
        </div>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-800">
            <CheckCircle2
              className={`h-3.5 w-3.5 ${health.isSuccess ? "text-emerald-600" : "text-amber-500"}`}
            />
            {health.isSuccess ? "API Online" : health.isLoading ? "Checking API..." : "API Offline"}
          </span>
          <Link
            href="/login"
            className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
          >
            Sign in
          </Link>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-16">
        <div className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-widest text-emerald-700 mb-3">
            Student Career & Placement Intelligence
          </p>
          <h1 className="text-3xl sm:text-4xl md:text-5xl font-bold tracking-tight text-slate-900 leading-tight">
            Quantify your placement readiness and close skill gaps with explainable ML.
          </h1>
          <p className="mt-4 sm:mt-5 text-base sm:text-lg text-slate-600 leading-relaxed">
            Dron-AI unifies your academic records, GitHub commits, LeetCode problem solving, and
            mock interview practice into a single actionable roadmap.
          </p>
          <div className="mt-7 sm:mt-8 flex flex-col sm:flex-row gap-3">
            <Link
              href="/dashboard"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white shadow-sm"
            >
              Open Dashboard <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-sm font-medium text-emerald-900"
            >
              Create Student Account
            </Link>
          </div>
        </div>

        <section className="mt-16 grid grid-cols-1 md:grid-cols-2 gap-5">
          {features.map(({ title, description, icon: Icon }) => (
            <div
              key={title}
              className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm hover:border-emerald-300 transition-colors"
            >
              <div className="h-10 w-10 rounded-lg bg-emerald-50 border border-emerald-200 flex items-center justify-center mb-3">
                <Icon className="h-5 w-5 text-emerald-600" />
              </div>
              <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
              <p className="mt-2 text-sm text-slate-600 leading-relaxed">{description}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
