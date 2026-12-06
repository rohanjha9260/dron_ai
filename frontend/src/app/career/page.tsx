"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";

export default function CareerPage() {
  const pathsQuery = useQuery({
    queryKey: ["career-paths"],
    queryFn: api.listCareerPaths,
    retry: false,
  });

  const recommendMutation = useMutation({
    mutationFn: () => api.recommendCareers(5),
  });

  return (
    <AppShell
      title="Career Match & Skill Gaps"
      subtitle="Cosine similarity matching against target engineering career vectors"
    >
      <div className="mb-6">
        <button
          type="button"
          onClick={() => recommendMutation.mutate()}
          disabled={recommendMutation.isPending}
          className="px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white shadow-sm"
        >
          {recommendMutation.isPending ? "Computing Matches..." : "Analyze Career Fit"}
        </button>
      </div>

      {recommendMutation.isError && (
        <div className="mb-6 rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700">
          {recommendMutation.error.message}
        </div>
      )}

      {recommendMutation.data && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
          {recommendMutation.data.recommendations.map((rec) => (
            <div
              key={rec.slug}
              className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-5 space-y-2"
            >
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-slate-900">{rec.career_name}</h2>
                <span className="text-sm font-bold text-emerald-700">
                  {rec.match_pct.toFixed(1)}%
                </span>
              </div>
              <div className="h-2 rounded-full bg-emerald-100 overflow-hidden">
                <div
                  className="h-full bg-emerald-500"
                  style={{ width: `${Math.min(100, Math.max(0, rec.match_pct))}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3">Available Career Tracks</h2>
        {pathsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading career catalog...</p>
        ) : pathsQuery.isError ? (
          <p className="text-sm text-rose-600">{pathsQuery.error.message}</p>
        ) : !pathsQuery.data ? (
          <p className="text-sm text-slate-500">No career tracks available.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {pathsQuery.data.paths.map((p) => (
              <div
                key={p.slug}
                className="rounded-lg border border-emerald-100 bg-emerald-50/30 p-3.5 text-sm"
              >
                <p className="font-medium text-slate-900">{p.name}</p>
                {p.description && <p className="text-xs text-slate-600 mt-1">{p.description}</p>}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
