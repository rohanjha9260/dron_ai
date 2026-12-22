"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

const FILLER_WORDS = ["um", "uh", "like", "basically", "actually", "you know"];

const GD_PLAYBOOK = [
  {
    title: "1. The Structured Initiator",
    tip: "Frame the discussion with 2-3 clear pillars in the first 30 seconds instead of rushing into opinions.",
  },
  {
    title: "2. The Data & Metric Driver",
    tip: "Anchor arguments with concrete metrics, trade-offs, or real engineering constraints.",
  },
  {
    title: "3. The Harmonizer & Moderator",
    tip: "Bridge opposing viewpoints and invite quieter teammates in to show leadership.",
  },
  {
    title: "4. The Objective Summarizer",
    tip: "Synthesize consensus points and action items cleanly in the closing minute.",
  },
];

export default function SoftSkillsPage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");

  const [pitchText, setPitchText] = useState("");
  const [secondsLeft, setSecondsLeft] = useState(60);
  const [timerActive, setTimerActive] = useState(false);

  const [communication, setCommunication] = useState(78);
  const [leadership, setLeadership] = useState(72);
  const [teamwork, setTeamwork] = useState(82);
  const [problemSolving, setProblemSolving] = useState(80);
  const [adaptability, setAdaptability] = useState(76);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!timerActive || secondsLeft <= 0) return;
    const id = setTimeout(() => setSecondsLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearTimeout(id);
  }, [timerActive, secondsLeft]);

  const words = pitchText.trim() ? pitchText.trim().split(/\s+/) : [];
  const lowerText = pitchText.toLowerCase();
  const fillerCount = FILLER_WORDS.reduce((acc, fw) => {
    const matches = lowerText.match(new RegExp(`\\b${fw}\\b`, "g"));
    return acc + (matches ? matches.length : 0);
  }, 0);
  const elapsed = Math.max(1, 60 - secondsLeft);
  const wpm = Math.round((words.length / elapsed) * 60);

  const radarData = [
    { trait: "Communication", score: communication },
    { trait: "Leadership", score: leadership },
    { trait: "Teamwork", score: teamwork },
    { trait: "Problem Solving", score: problemSolving },
    { trait: "Adaptability", score: adaptability },
  ];

  const avgSoftScore = Math.round(
    (communication + leadership + teamwork + problemSolving + adaptability) / 5
  );

  const syncScoreMutation = useMutation({
    mutationFn: () => api.updateSkills({ communication_score: avgSoftScore }),
    onSuccess: () => {
      setSavedNotice(`Synced communication_score (${avgSoftScore}/100) to your ML profile.`);
      void queryClient.invalidateQueries({ queryKey: ["student-profile", userId] });
    },
  });

  return (
    <AppShell
      title="Soft Skills & Communication Hub"
      subtitle="Technical skills get you the interview. Soft skills get you the offer."
    >
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              60-Second Elevator Pitch Analyzer
            </h2>
            <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800">
              {secondsLeft}s
            </span>
          </div>
          <div>
            <label htmlFor="pitch-input" className="block text-xs font-medium text-slate-700 mb-1">
              Draft or paste your 60-second introduction
            </label>
            <textarea
              id="pitch-input"
              rows={5}
              value={pitchText}
              onChange={(e) => setPitchText(e.target.value)}
              placeholder="Hi, I'm a final-year CS student specializing in backend systems and applied ML..."
              className="w-full rounded-lg border border-slate-300 bg-white p-3 text-sm text-slate-900"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setTimerActive((v) => !v)}
              className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
            >
              {timerActive ? "Pause Timer" : "Start 60s Timer"}
            </button>
            <button
              type="button"
              onClick={() => {
                setTimerActive(false);
                setSecondsLeft(60);
              }}
              className="px-4 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50 text-xs font-medium text-emerald-900"
            >
              Reset
            </button>
          </div>
          <div className="grid grid-cols-3 gap-3 pt-2">
            <div className="rounded-lg border border-emerald-100 bg-emerald-50/40 p-3">
              <p className="text-xs text-slate-500">Words</p>
              <p className="text-lg font-bold text-slate-900">{words.length}</p>
            </div>
            <div className="rounded-lg border border-emerald-100 bg-emerald-50/40 p-3">
              <p className="text-xs text-slate-500">Pace (WPM)</p>
              <p className="text-lg font-bold text-emerald-700">{wpm}</p>
            </div>
            <div className="rounded-lg border border-emerald-100 bg-emerald-50/40 p-3">
              <p className="text-xs text-slate-500">Filler Words</p>
              <p className="text-lg font-bold text-amber-700">{fillerCount}</p>
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-emerald-100 bg-emerald-50/30 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">5D Soft Skills Balance Map</h2>
            <span className="text-xs font-semibold text-emerald-700">Avg: {avgSoftScore}/100</span>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke="#bbf7d0" />
                <PolarAngleAxis dataKey="trait" tick={{ fill: "#334155", fontSize: 11 }} />
                <Tooltip />
                <Radar
                  dataKey="score"
                  stroke="#10b981"
                  fill="#10b981"
                  fillOpacity={0.35}
                />
              </RadarChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {[
              { id: "soft-comm", label: "Communication", val: communication, set: setCommunication },
              { id: "soft-lead", label: "Leadership", val: leadership, set: setLeadership },
              { id: "soft-team", label: "Teamwork", val: teamwork, set: setTeamwork },
              { id: "soft-ps", label: "Problem Solving", val: problemSolving, set: setProblemSolving },
              { id: "soft-adapt", label: "Adaptability", val: adaptability, set: setAdaptability },
            ].map((s) => (
              <div key={s.id}>
                <label htmlFor={s.id} className="flex justify-between text-xs text-slate-700 mb-1">
                  <span>{s.label}</span>
                  <span className="font-semibold">{s.val}</span>
                </label>
                <input
                  id={s.id}
                  type="range"
                  min={1}
                  max={100}
                  value={s.val}
                  onChange={(e) => s.set(Number(e.target.value))}
                  className="w-full accent-emerald-600"
                />
              </div>
            ))}
          </div>
          <button
            type="button"
            onClick={() => syncScoreMutation.mutate()}
            disabled={syncScoreMutation.isPending}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
          >
            {syncScoreMutation.isPending ? "Syncing..." : "Sync Score to Profile"}
          </button>
          {savedNotice && <p className="text-xs text-emerald-700 font-medium">{savedNotice}</p>}
          {syncScoreMutation.isError && (
            <p className="text-xs text-rose-600">{syncScoreMutation.error.message}</p>
          )}
        </section>
      </div>

      <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-4">
          Campus Group Discussion (GD) Playbook
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {GD_PLAYBOOK.map((item) => (
            <div
              key={item.title}
              className="rounded-lg border border-emerald-100 bg-emerald-50/30 p-4"
            >
              <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
              <p className="text-xs text-slate-600 mt-1 leading-relaxed">{item.tip}</p>
            </div>
          ))}
        </div>
      </section>
    </AppShell>
  );
}
