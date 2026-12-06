"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function PlacementPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");
  const historyQuery = useQuery({
    queryKey: ["predictions-history", userId],
    queryFn: api.getPredictions,
    retry: false,
  });

  const predictMutation = useMutation({
    mutationFn: () => api.predictPlacement(true),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["predictions-history", userId] });
    },
  });

  const result = predictMutation.data;
  const chartData = result
    ? Object.entries(result.shap_values || result.feature_importance)
        .slice(0, 8)
        .map(([feature, value]) => ({
          feature,
          impact: Number(value.toFixed(4)),
        }))
    : [];

  return (
    <AppShell
      title="Placement Readiness ML"
      subtitle="Real-time XGBoost inference (<5ms SLA) with SHAP feature attributions"
    >
      <div className="mb-6 flex items-center justify-between gap-4">
        <button
          type="button"
          onClick={() => predictMutation.mutate()}
          disabled={predictMutation.isPending}
          className="px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white shadow-sm"
        >
          {predictMutation.isPending ? "Running XGBoost + SHAP..." : "Run Placement Prediction"}
        </button>
      </div>

      {predictMutation.isError && (
        <div className="mb-6 rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700">
          {predictMutation.error.message}
        </div>
      )}

      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
          <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-6">
            <p className="text-xs text-slate-500">Placement Probability</p>
            <p className="text-4xl font-bold text-emerald-700 mt-2">
              {Math.round(result.placement_probability * 100)}%
            </p>
            <p className="text-sm font-medium text-slate-900 mt-2">{result.readiness_tier}</p>
            <p className="text-xs text-slate-500 mt-4">Top factors:</p>
            <ul className="mt-1 space-y-1 text-xs text-slate-700">
              {result.top_factors.map((f) => (
                <li key={f}>• {f}</li>
              ))}
            </ul>
          </div>

          <div className="lg:col-span-2 rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900 mb-4">SHAP / Feature Drivers</h2>
            <div className="h-64 w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} layout="vertical" margin={{ left: 4, right: 12 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" stroke="#475569" />
                  <YAxis
                    dataKey="feature"
                    type="category"
                    width={96}
                    tick={{ fontSize: 11 }}
                    stroke="#475569"
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      borderColor: "#bbf7d0",
                      color: "#0f172a",
                    }}
                  />
                  <Bar dataKey="impact" fill="#10b981" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-3">Prediction History</h2>
        {historyQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading history...</p>
        ) : historyQuery.isError ? (
          <p className="text-sm text-rose-600">{historyQuery.error.message}</p>
        ) : !historyQuery.data || historyQuery.data.items.length === 0 ? (
          <p className="text-sm text-slate-500">No predictions recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {historyQuery.data.items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between rounded-lg border border-emerald-100 bg-emerald-50/30 px-4 py-2.5 text-sm"
              >
                <span className="font-medium text-slate-900">{item.readiness_tier}</span>
                <span className="text-emerald-700 font-semibold">
                  {Math.round(item.placement_probability * 100)}%
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
