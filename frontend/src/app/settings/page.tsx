"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function SettingsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { user, logout } = useAuthStore();
  const userId = user?.id ?? "anon";

  const healthQuery = useQuery({
    queryKey: ["settings-api-health"],
    queryFn: api.health,
    retry: false,
  });

  const mlHealthQuery = useQuery({
    queryKey: ["settings-ml-health"],
    queryFn: api.mlHealth,
    retry: false,
  });

  const [targetCareer, setTargetCareer] = useState(
    user?.profile?.target_career_slug || "software-engineer"
  );
  const [branch, setBranch] = useState(user?.profile?.academic_branch || "");
  const [goalSaved, setGoalSaved] = useState<string | null>(null);

  const goalMutation = useMutation({
    mutationFn: () =>
      api.updateProfile({
        target_career_slug: targetCareer,
        ...(branch.trim() ? { academic_branch: branch.trim() } : {}),
      }),
    onSuccess: () => {
      setGoalSaved("Target career & preferences saved.");
      void queryClient.invalidateQueries({ queryKey: ["student-profile", userId] });
    },
  });

  function handleGoalSave(e: FormEvent) {
    e.preventDefault();
    setGoalSaved(null);
    goalMutation.mutate();
  }

  return (
    <AppShell
      title="Settings & Configuration"
      subtitle="Student identity goals, AI engine connectivity, and session controls"
    >
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form
          onSubmit={handleGoalSave}
          className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4"
        >
          <h2 className="text-base font-semibold text-slate-900">
            Student Identity & Target Goal
          </h2>
          <div>
            <label
              htmlFor="settings-career"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Target Career Track
            </label>
            <select
              id="settings-career"
              value={targetCareer}
              onChange={(e) => setTargetCareer(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="software-engineer">Software Engineer</option>
              <option value="ml-engineer">ML Engineer</option>
              <option value="data-analyst">Data Analyst</option>
              <option value="web-developer">Web Developer</option>
              <option value="devops-engineer">DevOps Engineer</option>
              <option value="cloud-architect">Cloud Architect</option>
              <option value="cybersecurity-analyst">Cybersecurity Analyst</option>
            </select>
          </div>
          <div>
            <label
              htmlFor="settings-branch"
              className="block text-xs font-medium text-slate-700 mb-1"
            >
              Academic Branch
            </label>
            <input
              id="settings-branch"
              type="text"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              placeholder={user?.profile?.academic_branch || "Computer Science"}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <button
            type="submit"
            disabled={goalMutation.isPending}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
          >
            {goalMutation.isPending ? "Saving..." : "Save Preferences"}
          </button>
          {goalSaved && <p className="text-xs text-emerald-700 font-medium">{goalSaved}</p>}
          {goalMutation.isError && (
            <p className="text-xs text-rose-600">{goalMutation.error.message}</p>
          )}
        </form>

        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-6 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            AI Engine & Model Connectivity
          </h2>
          <div className="space-y-2 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-emerald-100 bg-white px-4 py-2.5">
              <span className="text-slate-700">FastAPI Backend</span>
              <span className="text-xs font-medium px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                {healthQuery.isSuccess
                  ? healthQuery.data.status
                  : healthQuery.isLoading
                    ? "checking"
                    : "offline"}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-emerald-100 bg-white px-4 py-2.5">
              <span className="text-slate-700">ML Inference Engine</span>
              <span className="text-xs font-medium px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                {mlHealthQuery.isSuccess
                  ? mlHealthQuery.data.status
                  : mlHealthQuery.isLoading
                    ? "checking"
                    : "unavailable"}
              </span>
            </div>
          </div>

          <div className="pt-3 border-t border-emerald-200/80 flex items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-slate-900">Session Security</p>
              <p className="text-xs text-slate-500">
                Sign out and clear local TanStack Query cache.
              </p>
            </div>
            <button
              type="button"
              onClick={async () => {
                await logout();
                router.push("/login");
              }}
              className="px-4 py-2 rounded-lg border border-rose-300 bg-white hover:bg-rose-50 text-xs font-medium text-rose-700"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
