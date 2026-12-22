"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function RoadmapPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");
  const [targetCareer, setTargetCareer] = useState("ml-engineer");

  const roadmapsQuery = useQuery({
    queryKey: ["roadmaps-list", userId],
    queryFn: api.listRoadmaps,
    retry: false,
  });

  const generateMutation = useMutation({
    mutationFn: (career: string) => api.generateRoadmap(career, 4),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["roadmaps-list", userId] });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: ({
      roadmapId,
      taskId,
      isCompleted,
    }: {
      roadmapId: string;
      taskId: string;
      isCompleted: boolean;
    }) => api.updateRoadmapTask(roadmapId, taskId, isCompleted),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["roadmaps-list", userId] });
    },
  });

  function handleGenerate(e: FormEvent) {
    e.preventDefault();
    generateMutation.mutate(targetCareer);
  }

  return (
    <AppShell
      title="Learning Roadmap"
      subtitle="Phased study milestones generated from your skill gap analysis"
    >
      <form onSubmit={handleGenerate} className="mb-6 flex flex-col sm:flex-row sm:items-end gap-3">
        <div>
          <label
            htmlFor="roadmap-career-select"
            className="block text-xs font-medium text-slate-700 mb-1"
          >
            Target Career Path
          </label>
          <select
            id="roadmap-career-select"
            value={targetCareer}
            onChange={(e) => setTargetCareer(e.target.value)}
            className="w-full sm:w-auto rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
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
        <button
          type="submit"
          disabled={generateMutation.isPending}
          className="w-full sm:w-auto px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium text-white shadow-sm"
        >
          {generateMutation.isPending ? "Generating..." : "Generate Roadmap"}
        </button>
      </form>

      {generateMutation.isError && (
        <div className="mb-6 rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700">
          {generateMutation.error.message}
        </div>
      )}

      {toggleMutation.isError && (
        <div
          role="alert"
          className="mb-6 rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700"
        >
          Failed to update task: {toggleMutation.error.message}
        </div>
      )}

      {roadmapsQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading roadmaps...</p>
      ) : roadmapsQuery.isError ? (
        <p className="text-sm text-rose-600">{roadmapsQuery.error.message}</p>
      ) : !roadmapsQuery.data?.roadmaps?.length ? (
        <p className="text-sm text-slate-500">No roadmaps yet. Select a target role above.</p>
      ) : (
        <div className="space-y-6">
          {roadmapsQuery.data.roadmaps.map((roadmap) => {
            const phaseCount = Array.isArray(roadmap.phases_json)
              ? roadmap.phases_json.length
              : (roadmap.total_phases ?? new Set(roadmap.tasks.map((t) => t.phase_number)).size);
            return (
            <div
              key={roadmap.id}
              className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">
                  {roadmap.target_career_path}
                </h2>
                <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800 font-medium">
                  {phaseCount} Phases
                </span>
              </div>
              <div className="space-y-2">
                {roadmap.tasks.map((task) => (
                  <label
                    key={task.id}
                    className="flex items-start gap-3 rounded-lg border border-emerald-100 bg-emerald-50/30 p-3 cursor-pointer hover:border-emerald-300"
                  >
                    <input
                      type="checkbox"
                      checked={task.is_completed}
                      onChange={(e) =>
                        toggleMutation.mutate({
                          roadmapId: roadmap.id,
                          taskId: task.id,
                          isCompleted: e.target.checked,
                        })
                      }
                      className="mt-1 h-4 w-4 rounded border-emerald-400 accent-emerald-600"
                    />
                    <div>
                      <p
                        className={`text-sm font-medium ${
                          task.is_completed ? "line-through text-slate-400" : "text-slate-900"
                        }`}
                      >
                        Phase {task.phase_number}: {task.title}
                      </p>
                      {task.description && (
                        <p className="text-xs text-slate-600 mt-0.5">{task.description}</p>
                      )}
                    </div>
                  </label>
                ))}
              </div>
            </div>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
