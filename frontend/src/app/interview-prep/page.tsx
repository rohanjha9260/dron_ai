"use client";

import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";

const RED_FLAGS = [
  {
    title: "Listing Technologies You Barely Know",
    detail: "If it is on your resume, expect deep follow-up questions on internals and trade-offs.",
  },
  {
    title: "Jumping Into Code Without Clarification",
    detail: "Always clarify input constraints, edge cases, and expected scale before coding.",
  },
  {
    title: "Silent Thinking (The Black Box Candidate)",
    detail: "Narrate your thought process, complexity trade-offs, and test cases aloud.",
  },
];

export default function InterviewPrepPage() {
  const [ctcLakhs, setCtcLakhs] = useState("12");
  const [bonusPct, setBonusPct] = useState("15");
  const [taxPct, setTaxPct] = useState("10");

  const [situation, setSituation] = useState("");
  const [task, setTask] = useState("");
  const [action, setAction] = useState("");
  const [result, setResult] = useState("");

  const ctcNum = Math.max(0, Number(ctcLakhs) || 0) * 100_000;
  const fixedBase = ctcNum * (1 - (Number(bonusPct) || 0) / 100);
  const netAnnual = fixedBase * (1 - (Number(taxPct) || 0) / 100);
  const monthlyInHand = Math.round(netAnnual / 12);

  return (
    <AppShell
      title="Interview Prep & Question Hub"
      subtitle="STAR behavioral builder, CTC reality calculator, and recruiter red-flag playbook"
    >
      <div className="mb-6 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Ready for a scored technical mock drill?
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Launch a persisted Q&A session with automated rubric evaluation.
          </p>
        </div>
        <Link
          href="/interview"
          className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white"
        >
          Open Mock Interview
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            CTC vs In-Hand Salary Reality Calculator
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label htmlFor="ctc-lakhs" className="block text-xs font-medium text-slate-700 mb-1">
                Annual CTC (LPA)
              </label>
              <input
                id="ctc-lakhs"
                type="number"
                min={0}
                step="0.5"
                value={ctcLakhs}
                onChange={(e) => setCtcLakhs(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="ctc-bonus" className="block text-xs font-medium text-slate-700 mb-1">
                Variable / Bonus (%)
              </label>
              <input
                id="ctc-bonus"
                type="number"
                min={0}
                max={60}
                value={bonusPct}
                onChange={(e) => setBonusPct(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="ctc-tax" className="block text-xs font-medium text-slate-700 mb-1">
                Tax + PF Est. (%)
              </label>
              <input
                id="ctc-tax"
                type="number"
                min={0}
                max={45}
                value={taxPct}
                onChange={(e) => setTaxPct(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </div>
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-4">
            <p className="text-xs text-slate-500">Estimated Monthly In-Hand</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1">
              ₹{monthlyInHand.toLocaleString("en-IN")} / mo
            </p>
          </div>
        </section>

        <section className="rounded-xl border border-emerald-100 bg-emerald-50/30 p-6 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            Interactive STAR Behavioral Answer Builder
          </h2>
          {[
            { id: "star-s", label: "Situation", val: situation, set: setSituation },
            { id: "star-t", label: "Task", val: task, set: setTask },
            { id: "star-a", label: "Action", val: action, set: setAction },
            { id: "star-r", label: "Result", val: result, set: setResult },
          ].map((item) => (
            <div key={item.id}>
              <label htmlFor={item.id} className="block text-xs font-medium text-slate-700 mb-1">
                {item.label}
              </label>
              <input
                id={item.id}
                type="text"
                value={item.val}
                onChange={(e) => item.set(e.target.value)}
                placeholder={`Describe the ${item.label.toLowerCase()}...`}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
              />
            </div>
          ))}
        </section>
      </div>

      <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900 mb-4">
          Recruiter Red Flags: What Gets Freshers Rejected
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {RED_FLAGS.map((flag) => (
            <div key={flag.title} className="rounded-lg border border-rose-200 bg-rose-50/50 p-4">
              <h3 className="text-sm font-semibold text-rose-900">{flag.title}</h3>
              <p className="text-xs text-rose-800 mt-1 leading-relaxed">{flag.detail}</p>
            </div>
          ))}
        </div>
      </section>
    </AppShell>
  );
}
