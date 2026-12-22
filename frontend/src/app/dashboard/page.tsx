"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function DashboardPage() {
  const userId = useAuthStore((s) => s.user?.id ?? "anon");

  const profileQuery = useQuery({
    queryKey: ["student-profile", userId],
    queryFn: api.getProfile,
    retry: false,
  });

  const predictionsQuery = useQuery({
    queryKey: ["predictions-history", userId],
    queryFn: api.getPredictions,
    enabled: profileQuery.isSuccess,
    retry: false,
  });

  const telemetryQuery = useQuery({
    queryKey: ["telemetry-snapshot", userId],
    queryFn: api.getTelemetry,
    enabled: profileQuery.isSuccess,
    retry: false,
  });

  if (profileQuery.isLoading) {
    return (
      <AppShell title="Dashboard" subtitle="Loading student intelligence overview...">
        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-8 text-sm text-slate-600">
          Loading your profile, academic history, and ML readiness...
        </div>
      </AppShell>
    );
  }

  if (profileQuery.isError || !profileQuery.data) {
    const isUnauthorized =
      profileQuery.error instanceof ApiError && profileQuery.error.status === 401;
    return (
      <AppShell title="Dashboard" subtitle="Student career & placement overview">
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-8 space-y-4">
          <h2 className="text-lg font-semibold text-slate-900">
            {isUnauthorized ? "Sign in required" : "Unable to load dashboard"}
          </h2>
          <p className="text-sm text-slate-600">
            {isUnauthorized
              ? "Please sign in with your student account to view live predictions, academics, and roadmaps."
              : profileQuery.error?.message ?? "No profile data returned."}
          </p>
          <Link
            href="/login"
            className="inline-block px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
          >
            Go to Sign In
          </Link>
        </div>
      </AppShell>
    );
  }

  const { user, academics, skills } = profileQuery.data;
  const latestAcademic = academics[academics.length - 1];
  const latestPrediction = predictionsQuery.data?.items?.[0];
  const telemetry = telemetryQuery.data;

  return (
    <AppShell
      title={`Welcome, ${user.profile?.full_name || user.email}`}
      subtitle={`${user.profile?.academic_branch || "Branch unset"} · Cohort ${
        user.profile?.cohort_year || "Unset"
      }`}
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-5">
          <p className="text-xs text-slate-500">Latest CGPA</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">
            {latestAcademic ? latestAcademic.cgpa.toFixed(2) : "—"}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {latestAcademic ? `Semester ${latestAcademic.semester}` : "No semesters recorded"}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-5">
          <p className="text-xs text-slate-500">Placement Readiness</p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">
            {latestPrediction ? `${Math.round(latestPrediction.placement_probability * 100)}%` : "—"}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {latestPrediction ? latestPrediction.readiness_tier : "Run prediction in Placement ML"}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-5">
          <p className="text-xs text-slate-500">DSA & Coding</p>
          <p className="text-2xl font-bold text-emerald-600 mt-1">
            {skills ? `${skills.dsa_score.toFixed(0)} / 100` : "—"}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {skills ? `${skills.problems_solved} LeetCode solved` : "Complete skills profile"}
          </p>
        </div>

        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-5">
          <p className="text-xs text-slate-500">Telemetry Status</p>
          <p className="text-lg font-semibold text-slate-900 mt-1 capitalize">
            {telemetry ? telemetry.github_status : "unlinked"}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {telemetry?.github_handle ? `@${telemetry.github_handle}` : "Link GitHub / LeetCode"}
          </p>
        </div>
      </div>

      {(!latestAcademic || !skills) && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-5 mb-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold text-amber-900">Complete Onboarding</h2>
            <p className="text-xs text-amber-800 mt-1">
              Add at least one academic semester and skill assessment to unlock ML placement
              predictions.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {!latestAcademic && (
              <Link
                href="/academics"
                className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
              >
                Add Semester Academics
              </Link>
            )}
            {!skills && (
              <Link
                href="/profile"
                className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white"
              >
                Update Profile & Skills
              </Link>
            )}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Link
          href="/placement"
          className="rounded-xl border border-emerald-100 bg-white p-5 shadow-sm hover:border-emerald-300 transition-colors"
        >
          <h3 className="font-semibold text-slate-900">Run Placement Prediction</h3>
          <p className="text-xs text-slate-600 mt-1">
            Generate XGBoost readiness probability with SHAP feature drivers.
          </p>
        </Link>
        <Link
          href="/career"
          className="rounded-xl border border-emerald-100 bg-white p-5 shadow-sm hover:border-emerald-300 transition-colors"
        >
          <h3 className="font-semibold text-slate-900">Explore Career Matches</h3>
          <p className="text-xs text-slate-600 mt-1">
            Rank 7 tech roles by cosine similarity and inspect skill gaps.
          </p>
        </Link>
        <Link
          href="/roadmap"
          className="rounded-xl border border-emerald-100 bg-white p-5 shadow-sm hover:border-emerald-300 transition-colors"
        >
          <h3 className="font-semibold text-slate-900">Generate Learning Roadmap</h3>
          <p className="text-xs text-slate-600 mt-1">
            Build a phased study plan and track task completion.
          </p>
        </Link>
      </div>
    </AppShell>
  );
}
