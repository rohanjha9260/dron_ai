"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

export default function ProfilePage() {
  const queryClient = useQueryClient();
  const userId = useAuthStore((s) => s.user?.id ?? "anon");

  const profileQuery = useQuery({
    queryKey: ["student-profile", userId],
    queryFn: api.getProfile,
    retry: false,
  });

  const [fullNameDraft, setFullNameDraft] = useState<string | null>(null);
  const [branchDraft, setBranchDraft] = useState<string | null>(null);
  const [bioDraft, setBioDraft] = useState<string | null>(null);

  const [skillDrafts, setSkillDrafts] = useState<Record<string, string>>({});
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const fetchedProfile = profileQuery.data?.user.profile;
  const fetchedSkills = profileQuery.data?.skills;

  const fullName = fullNameDraft ?? fetchedProfile?.full_name ?? "";
  const branch = branchDraft ?? fetchedProfile?.academic_branch ?? "";
  const bio = bioDraft ?? fetchedProfile?.bio ?? "";

  const dsa = skillDrafts.dsa_score ?? String(fetchedSkills?.dsa_score ?? 70);
  const pythonProf = skillDrafts.python_prof ?? String(fetchedSkills?.python_prof ?? 75);
  const cppProf = skillDrafts.cpp_prof ?? String(fetchedSkills?.cpp_prof ?? 65);
  const aiml = skillDrafts.aiml_knowledge ?? String(fetchedSkills?.aiml_knowledge ?? 60);
  const projects = skillDrafts.project_count ?? String(fetchedSkills?.project_count ?? 3);
  const comm = skillDrafts.communication_score ?? String(fetchedSkills?.communication_score ?? 75);
  const internships = skillDrafts.internship_exp ?? String(fetchedSkills?.internship_exp ?? 1);

  const saveMutation = useMutation({
    mutationFn: async () => {
      const profileUpdate: Record<string, string | null> = {};
      if (fullNameDraft !== null && fullNameDraft.trim() !== (fetchedProfile?.full_name ?? "")) {
        profileUpdate.full_name = fullNameDraft.trim() || null;
      }
      if (
        branchDraft !== null &&
        branchDraft.trim() !== (fetchedProfile?.academic_branch ?? "")
      ) {
        profileUpdate.academic_branch = branchDraft.trim() || null;
      }
      if (bioDraft !== null && bioDraft.trim() !== (fetchedProfile?.bio ?? "")) {
        profileUpdate.bio = bioDraft.trim() || null;
      }
      if (Object.keys(profileUpdate).length > 0) {
        await api.updateProfile(profileUpdate);
      }
      await api.updateSkills({
        dsa_score: Number(dsa),
        python_prof: Number(pythonProf),
        cpp_prof: Number(cppProf),
        aiml_knowledge: Number(aiml),
        project_count: Number(projects),
        communication_score: Number(comm),
        internship_exp: Number(internships),
      });
    },
    onSuccess: () => {
      setFullNameDraft(null);
      setBranchDraft(null);
      setBioDraft(null);
      setSkillDrafts({});
      setSavedMsg("Profile and skills updated.");
      void queryClient.invalidateQueries({ queryKey: ["student-profile", userId] });
    },
  });

  function handleSave(e: FormEvent) {
    e.preventDefault();
    setSavedMsg(null);
    saveMutation.mutate();
  }

  const skillFields = [
    { id: "skill-dsa", key: "dsa_score", label: "DSA (0-100)", value: dsa },
    { id: "skill-python", key: "python_prof", label: "Python (0-100)", value: pythonProf },
    { id: "skill-cpp", key: "cpp_prof", label: "C++ (0-100)", value: cppProf },
    { id: "skill-aiml", key: "aiml_knowledge", label: "AI/ML (0-100)", value: aiml },
    { id: "skill-comm", key: "communication_score", label: "Communication", value: comm },
    { id: "skill-projects", key: "project_count", label: "Projects", value: projects },
    {
      id: "skill-internships",
      key: "internship_exp",
      label: "Internships (mo)",
      value: internships,
    },
  ];

  return (
    <AppShell title="Student Profile & Skills" subtitle="Manage metadata and 10-D skill assessment">
      {profileQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading profile...</p>
      ) : profileQuery.isError ? (
        <p className="text-sm text-rose-600">{profileQuery.error.message}</p>
      ) : (
        <form
          onSubmit={handleSave}
          className="rounded-xl border border-emerald-100 bg-emerald-50/30 p-6 space-y-5 max-w-2xl"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="profile-full-name"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Full Name
              </label>
              <input
                id="profile-full-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullNameDraft(e.target.value)}
                placeholder="Full name"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
            <div>
              <label
                htmlFor="profile-branch"
                className="block text-xs font-medium text-slate-700 mb-1"
              >
                Branch
              </label>
              <input
                id="profile-branch"
                type="text"
                value={branch}
                onChange={(e) => setBranchDraft(e.target.value)}
                placeholder="Computer Science"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </div>
          </div>

          <div>
            <label htmlFor="profile-bio" className="block text-xs font-medium text-slate-700 mb-1">
              Bio
            </label>
            <textarea
              id="profile-bio"
              rows={2}
              value={bio}
              onChange={(e) => setBioDraft(e.target.value)}
              placeholder="Tell recruiters about yourself"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {skillFields.map(({ id, key, label, value }) => (
              <div key={id}>
                <label htmlFor={id} className="block text-xs font-medium text-slate-700 mb-1">
                  {label}
                </label>
                <input
                  id={id}
                  type="number"
                  value={value}
                  onChange={(e) =>
                    setSkillDrafts((prev) => ({ ...prev, [key]: e.target.value }))
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                />
              </div>
            ))}
          </div>

          <button
            type="submit"
            disabled={saveMutation.isPending || profileQuery.isLoading}
            className="px-5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-sm font-medium text-white shadow-sm"
          >
            {saveMutation.isPending ? "Saving..." : "Save Profile & Skills"}
          </button>

          {savedMsg && <p className="text-xs text-emerald-700 font-medium">{savedMsg}</p>}
          {saveMutation.isError && (
            <p className="text-xs text-rose-600">{saveMutation.error.message}</p>
          )}
        </form>
      )}
    </AppShell>
  );
}
