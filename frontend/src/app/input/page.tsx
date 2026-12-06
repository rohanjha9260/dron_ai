"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function InputIntakePage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");

  const [fullName, setFullName] = useState("");
  const [branch, setBranch] = useState("Computer Science");
  const [cohortYear, setCohortYear] = useState("2026");
  const [targetCareer, setTargetCareer] = useState("software-engineer");

  const [semester, setSemester] = useState("6");
  const [cgpa, setCgpa] = useState("8.4");
  const [attendance, setAttendance] = useState("88");
  const [backlogs, setBacklogs] = useState("0");

  const [dsa, setDsa] = useState("75");
  const [pythonProf, setPythonProf] = useState("80");
  const [cppProf, setCppProf] = useState("70");
  const [aiml, setAiml] = useState("65");
  const [projects, setProjects] = useState("3");
  const [comm, setComm] = useState("78");
  const [internships, setInternships] = useState("1");

  const [githubHandle, setGithubHandle] = useState("");
  const [leetcodeUsername, setLeetcodeUsername] = useState("");

  const intakeMutation = useMutation({
    mutationFn: async () => {
      const profilePayload: Record<string, unknown> = {
        academic_branch: branch.trim() || null,
        cohort_year: cohortYear ? Number(cohortYear) : null,
        target_career_slug: targetCareer,
      };
      if (fullName.trim()) {
        profilePayload.full_name = fullName.trim();
      }
      await api.updateProfile(profilePayload);
      await api.upsertAcademics([
        {
          semester: Number(semester),
          cgpa: Number(cgpa),
          attendance_pct: Number(attendance),
          active_backlogs: Number(backlogs),
        },
      ]);
      await api.updateSkills({
        dsa_score: Number(dsa),
        python_prof: Number(pythonProf),
        cpp_prof: Number(cppProf),
        aiml_knowledge: Number(aiml),
        project_count: Number(projects),
        communication_score: Number(comm),
        internship_exp: Number(internships),
      });
      if (githubHandle.trim() || leetcodeUsername.trim()) {
        await api.syncMetrics({
          github_handle: githubHandle.trim() || undefined,
          leetcode_username: leetcodeUsername.trim() || undefined,
        });
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["student-profile", userId] });
      void queryClient.invalidateQueries({ queryKey: ["academics-trajectory", userId] });
      void queryClient.invalidateQueries({ queryKey: ["telemetry-snapshot", userId] });
      router.push("/dashboard");
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    intakeMutation.mutate();
  }

  return (
    <AppShell
      title="Unified Profile Telemetry"
      subtitle="Student academic, coding, and skill profile intake in a single step"
    >
      <form onSubmit={handleSubmit} className="space-y-6 max-w-4xl">
        <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-base font-semibold text-slate-900">1. Identity & Target Goal</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label htmlFor="intake-name" className="block text-xs font-medium text-slate-700 mb-1">
                Full Name
              </label>
              <input
                id="intake-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Keep existing if blank"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="intake-branch" className="block text-xs font-medium text-slate-700 mb-1">
                Academic Branch
              </label>
              <input
                id="intake-branch"
                type="text"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="intake-cohort" className="block text-xs font-medium text-slate-700 mb-1">
                Cohort Year
              </label>
              <input
                id="intake-cohort"
                type="number"
                value={cohortYear}
                onChange={(e) => setCohortYear(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="intake-career" className="block text-xs font-medium text-slate-700 mb-1">
                Target Career
              </label>
              <select
                id="intake-career"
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
          </div>
        </section>

        <section className="rounded-xl border border-emerald-100 bg-emerald-50/30 p-6 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">2. Latest Semester Academics</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div>
              <label htmlFor="intake-sem" className="block text-xs font-medium text-slate-700 mb-1">
                Semester
              </label>
              <input
                id="intake-sem"
                type="number"
                min={1}
                max={12}
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="intake-cgpa" className="block text-xs font-medium text-slate-700 mb-1">
                CGPA (0-10)
              </label>
              <input
                id="intake-cgpa"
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
              <label htmlFor="intake-att" className="block text-xs font-medium text-slate-700 mb-1">
                Attendance (%)
              </label>
              <input
                id="intake-att"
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
              <label htmlFor="intake-backlogs" className="block text-xs font-medium text-slate-700 mb-1">
                Active Backlogs
              </label>
              <input
                id="intake-backlogs"
                type="number"
                min={0}
                value={backlogs}
                onChange={(e) => setBacklogs(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-emerald-100 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            3. Technical Skills & Developer Handles
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { id: "intake-dsa", label: "DSA (0-100)", val: dsa, set: setDsa },
              { id: "intake-py", label: "Python (0-100)", val: pythonProf, set: setPythonProf },
              { id: "intake-cpp", label: "C++ (0-100)", val: cppProf, set: setCppProf },
              { id: "intake-aiml", label: "AI/ML (0-100)", val: aiml, set: setAiml },
              { id: "intake-proj", label: "Projects", val: projects, set: setProjects },
              { id: "intake-comm", label: "Communication", val: comm, set: setComm },
              { id: "intake-int", label: "Internships (mo)", val: internships, set: setInternships },
            ].map((item) => (
              <div key={item.id}>
                <label htmlFor={item.id} className="block text-xs font-medium text-slate-700 mb-1">
                  {item.label}
                </label>
                <input
                  id={item.id}
                  type="number"
                  value={item.val}
                  onChange={(e) => item.set(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
            <div>
              <label htmlFor="intake-gh" className="block text-xs font-medium text-slate-700 mb-1">
                GitHub Handle (optional)
              </label>
              <input
                id="intake-gh"
                type="text"
                value={githubHandle}
                onChange={(e) => setGithubHandle(e.target.value)}
                placeholder="octocat"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label htmlFor="intake-lc" className="block text-xs font-medium text-slate-700 mb-1">
                LeetCode Username (optional)
              </label>
              <input
                id="intake-lc"
                type="text"
                value={leetcodeUsername}
                onChange={(e) => setLeetcodeUsername(e.target.value)}
                placeholder="neal_wu"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </div>
        </section>

        {intakeMutation.isError && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-sm text-rose-700"
          >
            {intakeMutation.error.message}
          </div>
        )}

        <button
          type="submit"
          disabled={intakeMutation.isPending}
          className="w-full sm:w-auto px-6 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white shadow-sm"
        >
          {intakeMutation.isPending ? "Saving Intake..." : "Save Intake & Open Dashboard"}
        </button>
      </form>
    </AppShell>
  );
}
