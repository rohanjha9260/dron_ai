"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function AcademicsPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");

  const academicsQuery = useQuery({
    queryKey: ["academics-trajectory", userId],
    queryFn: api.getAcademics,
    retry: false,
  });

  const [semester, setSemester] = useState("1");
  const [cgpa, setCgpa] = useState("8.5");
  const [recordAttendance, setRecordAttendance] = useState("90");
  const [backlogs, setBacklogs] = useState("0");

  const [attendance, setAttendance] = useState("88");
  const [studyHours, setStudyHours] = useState("18");

  const upsertMutation = useMutation({
    mutationFn: () =>
      api.upsertAcademics([
        {
          semester: Number(semester),
          cgpa: Number(cgpa),
          attendance_pct: Number(recordAttendance),
          active_backlogs: Number(backlogs),
        },
      ]),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["academics-trajectory", userId] });
      void queryClient.invalidateQueries({ queryKey: ["student-profile", userId] });
    },
  });

  const forecastMutation = useMutation({
    mutationFn: api.forecastAcademics,
  });

  function handleRecordSemester(e: FormEvent) {
    e.preventDefault();
    upsertMutation.mutate();
  }

  function handleForecast(e: FormEvent) {
    e.preventDefault();
    forecastMutation.mutate({
      attendance_pct: Number(attendance),
      study_hours_per_week: Number(studyHours),
    });
  }

  return (
    <AppShell
      title="Academic Analytics"
      subtitle="Semester CGPA trajectory & RandomForest academic performance forecast"
    >
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900 mb-4">CGPA Trajectory</h2>
            {academicsQuery.isLoading ? (
              <p className="text-sm text-slate-500">Loading academic trajectory...</p>
            ) : academicsQuery.isError ? (
              <p className="text-sm text-rose-600">{academicsQuery.error.message}</p>
            ) : !academicsQuery.data || academicsQuery.data.records.length === 0 ? (
              <p className="text-sm text-slate-500">
                No academic semesters recorded yet. Use the form below to record your semester CGPA.
              </p>
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={academicsQuery.data.records}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="semester" stroke="#475569" />
                    <YAxis domain={[0, 10]} stroke="#475569" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        borderColor: "#bbf7d0",
                        color: "#0f172a",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="cgpa"
                      stroke="#10b981"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: "#10b981" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <form
            onSubmit={handleRecordSemester}
            className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4"
          >
            <h2 className="text-base font-semibold text-slate-900">Record Semester</h2>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label htmlFor="acad-semester" className="block text-xs font-medium text-slate-700 mb-1">
                  Semester
                </label>
                <input
                  id="acad-semester"
                  type="number"
                  min={1}
                  max={12}
                  value={semester}
                  onChange={(e) => setSemester(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="acad-cgpa" className="block text-xs font-medium text-slate-700 mb-1">
                  CGPA (0-10)
                </label>
                <input
                  id="acad-cgpa"
                  type="number"
                  min={0}
                  max={10}
                  step="0.01"
                  value={cgpa}
                  onChange={(e) => setCgpa(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label
                  htmlFor="acad-attendance"
                  className="block text-xs font-medium text-slate-700 mb-1"
                >
                  Attendance (%)
                </label>
                <input
                  id="acad-attendance"
                  type="number"
                  min={0}
                  max={100}
                  step="0.5"
                  value={recordAttendance}
                  onChange={(e) => setRecordAttendance(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="acad-backlogs" className="block text-xs font-medium text-slate-700 mb-1">
                  Backlogs
                </label>
                <input
                  id="acad-backlogs"
                  type="number"
                  min={0}
                  max={20}
                  value={backlogs}
                  onChange={(e) => setBacklogs(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={upsertMutation.isPending}
              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
            >
              {upsertMutation.isPending ? "Saving..." : "Save Semester"}
            </button>
            {upsertMutation.isError && (
              <p className="text-xs text-rose-600">{upsertMutation.error.message}</p>
            )}
          </form>
        </div>

        <div className="rounded-xl border border-emerald-100 bg-emerald-50/40 p-6 h-fit">
          <h2 className="text-base font-semibold text-slate-900 mb-3">Marks Predictor</h2>
          <form onSubmit={handleForecast} className="space-y-4">
            <div>
              <label
                htmlFor="forecast-attendance"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Attendance (%)
              </label>
              <input
                id="forecast-attendance"
                type="number"
                min={0}
                max={100}
                step="0.5"
                value={attendance}
                onChange={(e) => setAttendance(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label
                htmlFor="forecast-study-hours"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Study Hours / Week
              </label>
              <input
                id="forecast-study-hours"
                type="number"
                min={0}
                max={100}
                step="1"
                value={studyHours}
                onChange={(e) => setStudyHours(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <button
              type="submit"
              disabled={forecastMutation.isPending}
              className="w-full py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white"
            >
              {forecastMutation.isPending ? "Predicting..." : "Forecast CGPA"}
            </button>
          </form>

          {forecastMutation.isError && (
            <p className="mt-3 text-xs text-rose-600">{forecastMutation.error.message}</p>
          )}
          {forecastMutation.data && (
            <div className="mt-4 rounded-lg border border-emerald-200 bg-white p-3 text-sm">
              <p className="text-slate-700">
                Predicted 10-scale:{" "}
                <strong className="text-emerald-700">
                  {forecastMutation.data.predicted_cgpa_10_scale.toFixed(2)}
                </strong>
              </p>
              <p className="text-xs text-slate-500 mt-1">
                4.0-scale equivalent: {forecastMutation.data.predicted_cgpa_4_scale.toFixed(2)}
              </p>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
