"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function InterviewPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");
  const [roleSlug, setRoleSlug] = useState("software-engineer");
  const [activeSession, setActiveSession] = useState<{
    id: string;
    questions: Array<{ code: string; prompt: string; focus: string }>;
  } | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  const [submitErrors, setSubmitErrors] = useState<Record<string, string>>({});

  const sessionsQuery = useQuery({
    queryKey: ["interview-sessions", userId],
    queryFn: api.listInterviews,
    retry: false,
  });

  const startMutation = useMutation({
    mutationFn: api.startInterview,
    onSuccess: (data) => {
      setActiveSession({ id: data.id, questions: data.questions });
      setAnswers({});
      setFeedback({});
      setSubmitErrors({});
      void queryClient.invalidateQueries({ queryKey: ["interview-sessions", userId] });
    },
  });

  const submitMutation = useMutation({
    mutationFn: ({
      sessionId,
      questionCode,
      answerText,
    }: {
      sessionId: string;
      questionCode: string;
      answerText: string;
    }) => api.submitInterviewResponse(sessionId, questionCode, answerText),
    onMutate: (vars) => {
      setFeedback((prev) => {
        const next = { ...prev };
        delete next[vars.questionCode];
        return next;
      });
      setSubmitErrors((prev) => {
        const next = { ...prev };
        delete next[vars.questionCode];
        return next;
      });
    },
    onSuccess: (data, vars) => {
      setFeedback((prev) => ({
        ...prev,
        [vars.questionCode]: `Score ${data.response.score.toFixed(0)}/100 — ${
          data.response.feedback
        }`,
      }));
      void queryClient.invalidateQueries({ queryKey: ["interview-sessions", userId] });
    },
    onError: (err, vars) => {
      setSubmitErrors((prev) => ({
        ...prev,
        [vars.questionCode]: err instanceof Error ? err.message : "Submission failed",
      }));
    },
  });

  function handleStart(e: FormEvent) {
    e.preventDefault();
    startMutation.mutate(roleSlug);
  }

  return (
    <AppShell
      title="AI Mock Interview"
      subtitle="Persisted role-specific technical Q&A sessions with automated rubric scoring"
    >
      <form onSubmit={handleStart} className="mb-4 flex flex-col sm:flex-row sm:items-end gap-3">
        <div>
          <label
            htmlFor="interview-role-select"
            className="block text-xs font-medium text-slate-700 mb-1"
          >
            Target Interview Role
          </label>
          <select
            id="interview-role-select"
            value={roleSlug}
            onChange={(e) => setRoleSlug(e.target.value)}
            className="w-full sm:w-auto rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="software-engineer">Software Engineer</option>
            <option value="ml-engineer">ML Engineer</option>
            <option value="data-analyst">Data Analyst</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={startMutation.isPending}
          className="w-full sm:w-auto px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white shadow-sm"
        >
          {startMutation.isPending ? "Starting..." : "Start Mock Interview"}
        </button>
      </form>

      {startMutation.isError && (
        <div
          role="alert"
          className="mb-6 rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700"
        >
          {startMutation.error.message}
        </div>
      )}

      {activeSession && (
        <div className="space-y-4 mb-8">
          {activeSession.questions.map((q) => (
            <div
              key={q.code}
              className="rounded-xl border border-emerald-100 bg-emerald-50/30 p-5 space-y-3"
            >
              <p id={`prompt-${q.code}`} className="text-sm font-semibold text-slate-900">
                {q.prompt}
              </p>
              <textarea
                rows={3}
                aria-labelledby={`prompt-${q.code}`}
                value={answers[q.code] || ""}
                onChange={(e) => setAnswers((p) => ({ ...p, [q.code]: e.target.value }))}
                placeholder="Write your technical answer..."
                className="w-full rounded-lg border border-slate-300 bg-white p-3 text-sm text-slate-900"
              />
              <div className="flex flex-wrap items-center justify-between gap-3">
                <button
                  type="button"
                  disabled={submitMutation.isPending}
                  onClick={() =>
                    submitMutation.mutate({
                      sessionId: activeSession.id,
                      questionCode: q.code,
                      answerText: answers[q.code] || "",
                    })
                  }
                  className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
                >
                  Submit Answer
                </button>
                {feedback[q.code] && (
                  <span className="text-xs text-emerald-700 font-medium">{feedback[q.code]}</span>
                )}
                {submitErrors[q.code] && (
                  <span role="alert" className="text-xs text-rose-600 font-medium">
                    {submitErrors[q.code]}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3">Past Sessions</h2>
        {sessionsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading interview sessions...</p>
        ) : sessionsQuery.isError ? (
          <p className="text-sm text-rose-600">{sessionsQuery.error.message}</p>
        ) : !sessionsQuery.data || sessionsQuery.data.items.length === 0 ? (
          <p className="text-sm text-slate-500">No interview sessions completed yet.</p>
        ) : (
          <div className="space-y-2">
            {sessionsQuery.data.items.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-lg border border-emerald-100 bg-emerald-50/30 px-4 py-2.5 text-sm"
              >
                <span className="text-slate-900 font-medium">{s.role_slug}</span>
                <span className="text-emerald-700">
                  {s.status} {s.overall_score != null ? `· ${s.overall_score.toFixed(0)}/100` : ""}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
