"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function TelemetryPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");
  const [githubHandle, setGithubHandle] = useState("");
  const [leetcodeUsername, setLeetcodeUsername] = useState("");
  const [taskInfo, setTaskInfo] = useState<string | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);

  const telemetryQuery = useQuery({
    queryKey: ["telemetry-snapshot", userId],
    queryFn: api.getTelemetry,
    retry: false,
  });

  const syncMutation = useMutation({
    mutationFn: api.syncMetrics,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["telemetry-snapshot", userId] });
    },
  });

  const asyncSyncMutation = useMutation({
    mutationFn: api.syncMetricsAsync,
    onSuccess: (data) => {
      setPollError(null);
      setTaskInfo(`Task ${data.task_id} (${data.mode}): ${data.status}`);
      if (["queued", "PENDING", "STARTED"].includes(data.status)) {
        setActiveTaskId(data.task_id);
      } else {
        setActiveTaskId(null);
        void queryClient.invalidateQueries({ queryKey: ["telemetry-snapshot", userId] });
      }
    },
  });

  useEffect(() => {
    if (!activeTaskId) return;
    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;
    let attempts = 0;
    let consecutiveErrors = 0;
    const maxAttempts = 20;
    const maxErrors = 3;

    const poll = async () => {
      if (cancelled) return;
      attempts += 1;
      try {
        const polled = await api.getMetricsTaskStatus(activeTaskId);
        if (cancelled) return;
        consecutiveErrors = 0;
        setTaskInfo(`Task ${polled.task_id} (${polled.mode}): ${polled.status}`);
        if (polled.status === "SUCCESS") {
          setActiveTaskId(null);
          void queryClient.invalidateQueries({ queryKey: ["telemetry-snapshot", userId] });
          return;
        }
        if (polled.status === "FAILURE") {
          setActiveTaskId(null);
          setPollError(polled.error || "Background telemetry sync failed.");
          void queryClient.invalidateQueries({ queryKey: ["telemetry-snapshot", userId] });
          return;
        }
      } catch (err) {
        if (cancelled) return;
        consecutiveErrors += 1;
        if (consecutiveErrors >= maxErrors) {
          setActiveTaskId(null);
          setPollError(
            err instanceof Error ? err.message : "Failed to poll telemetry sync status."
          );
          return;
        }
      }
      if (attempts >= maxAttempts) {
        setActiveTaskId(null);
        setPollError("Telemetry sync timed out while waiting for completion.");
        return;
      }
      timerId = setTimeout(poll, 1500);
    };

    timerId = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      if (timerId !== null) clearTimeout(timerId);
    };
  }, [activeTaskId, queryClient, userId]);

  function handleSync(e: FormEvent, isAsync: boolean) {
    e.preventDefault();
    setPollError(null);
    const payload = {
      github_handle: githubHandle.trim() || undefined,
      leetcode_username: leetcodeUsername.trim() || undefined,
    };
    if (isAsync) {
      asyncSyncMutation.mutate(payload);
    } else {
      syncMutation.mutate(payload);
    }
  }

  const snap = telemetryQuery.data;

  return (
    <AppShell
      title="Developer Telemetry"
      subtitle="GitHub & LeetCode sync with explicit available, stale, and unavailable indicators"
    >
      <form
        onSubmit={(e) => handleSync(e, false)}
        className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-6 mb-6 grid grid-cols-1 md:grid-cols-3 gap-4 items-end"
      >
        <div>
          <label
            htmlFor="telemetry-github-handle"
            className="block text-xs font-medium text-slate-700 mb-1"
          >
            GitHub Username
          </label>
          <input
            id="telemetry-github-handle"
            type="text"
            value={githubHandle}
            onChange={(e) => setGithubHandle(e.target.value)}
            placeholder={snap?.github_handle || "octocat"}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </div>
        <div>
          <label
            htmlFor="telemetry-leetcode-username"
            className="block text-xs font-medium text-slate-700 mb-1"
          >
            LeetCode Username
          </label>
          <input
            id="telemetry-leetcode-username"
            type="text"
            value={leetcodeUsername}
            onChange={(e) => setLeetcodeUsername(e.target.value)}
            placeholder={snap?.leetcode_username || "neal_wu"}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          />
        </div>
        <div className="flex flex-col sm:flex-row gap-2">
          <button
            type="submit"
            disabled={syncMutation.isPending}
            className="flex-1 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
          >
            {syncMutation.isPending ? "Syncing..." : "Sync Now"}
          </button>
          <button
            type="button"
            onClick={(e) => handleSync(e, true)}
            disabled={asyncSyncMutation.isPending}
            className="px-3 py-2 rounded-lg border border-emerald-300 bg-white hover:bg-emerald-50 text-sm text-emerald-900"
          >
            Async Queue
          </button>
        </div>
      </form>

      {taskInfo && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-800">
          {taskInfo}
        </div>
      )}

      {(syncMutation.isError || asyncSyncMutation.isError || pollError) && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm text-rose-700"
        >
          {pollError || (syncMutation.error || asyncSyncMutation.error)?.message}
        </div>
      )}

      {telemetryQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading telemetry snapshot...</p>
      ) : telemetryQuery.isError ? (
        <p className="text-sm text-rose-600">{telemetryQuery.error.message}</p>
      ) : snap ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">GitHub</h2>
              <span className="text-xs px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                {snap.github_status}
              </span>
            </div>
            <p className="text-2xl font-bold text-slate-900 mt-3">
              {snap.github?.total_commits ?? 0} commits
            </p>
            <p className="text-xs text-slate-500 mt-1">
              {snap.github?.public_repos ?? 0} public repos · {snap.github?.github_stars ?? 0} stars
            </p>
            {snap.github?.last_error && (
              <p className="text-xs text-amber-700 mt-2">{snap.github.last_error}</p>
            )}
          </div>

          <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">LeetCode</h2>
              <span className="text-xs px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                {snap.leetcode_status}
              </span>
            </div>
            <p className="text-2xl font-bold text-slate-900 mt-3">
              {snap.leetcode?.problems_solved ?? 0} solved
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Contest rating: {snap.leetcode?.contest_rating ?? 0} · Derived DSA score:{" "}
              {snap.dsa_score.toFixed(1)}
            </p>
            {snap.leetcode?.last_error && (
              <p className="text-xs text-amber-700 mt-2">{snap.leetcode.last_error}</p>
            )}
          </div>
        </div>
      ) : null}
    </AppShell>
  );
}
