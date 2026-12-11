/**
 * Dron-AI Balanced Single-Page Student Profile Controller
 * Clean, fast, and backed by StudentIntelligenceProfile & 13-D ML pipeline.
 */
(function () {
    "use strict";

    const TECH_OPTIONS = [
        "Python", "C++", "C", "Java", "JavaScript", "TypeScript", "Go", "Rust",
        "HTML", "CSS", "React", "Next.js", "Node.js", "FastAPI", "Flask", "Django",
        "Scikit-learn", "TensorFlow", "PyTorch", "Keras", "Hugging Face", "LangChain",
        "NumPy", "Pandas", "SQL", "PostgreSQL", "MongoDB", "Docker", "Kubernetes", "AWS"
    ];
    const PROF_LEVELS = ["Beginner", "Basic", "Intermediate", "Advanced", "Expert"];
    const SOFT_SKILLS = [
        { key: "communication", label: "Communication & Articulation" },
        { key: "problemSolving", label: "Problem Solving & Logic" },
        { key: "leadership", label: "Leadership" },
        { key: "teamCollaboration", label: "Team Collaboration" },
    ];
    const CAREER_DOMAINS = [
        "AI/ML Engineering", "Software Development", "Data Science",
        "Full Stack Development", "Backend Development", "Cloud Engineering", "DevOps", "Cybersecurity"
    ];

    let assessmentsState = {
        python: { status: "Not Started", score: null },
        dsa: { status: "Not Started", score: null },
        aptitude: { status: "Not Started", score: null },
        communication: { status: "Not Started", score: null },
    };

    function showBanner(msg, isError = false) {
        const banner = document.getElementById("intake-feedback-banner");
        if (!banner) return;
        banner.textContent = msg;
        banner.style.display = "block";
        banner.style.background = isError ? "#FEF2F2" : "#ECFDF5";
        banner.style.color = isError ? "#B91C1C" : "#15803D";
        banner.style.border = isError ? "1px solid #FCA5A5" : "1px solid #86EFAC";
    }

    function escapeHtml(v) {
        return String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function syncTechUniqueness() {
        const selects = Array.from(document.querySelectorAll("#tech-stack-list .tech-name-select"));
        const chosen = new Set(selects.map((s) => s.value.toLowerCase()));
        selects.forEach((sel) => {
            Array.from(sel.options).forEach((opt) => {
                opt.disabled = opt.value.toLowerCase() !== sel.value.toLowerCase() && chosen.has(opt.value.toLowerCase());
            });
        });
    }

    function addTechRow(item = {}) {
        const list = document.getElementById("tech-stack-list");
        if (!list) return;
        const chosen = new Set(Array.from(list.querySelectorAll(".tech-name-select")).map((s) => s.value.toLowerCase()));
        const resolved = item.name || TECH_OPTIONS.find((t) => !chosen.has(t.toLowerCase()));
        if (!resolved) return;
        if (item.name && chosen.has(item.name.toLowerCase())) {
            showBanner(`${item.name} is already added.`, true);
            return;
        }
        const opts = TECH_OPTIONS.includes(resolved) ? TECH_OPTIONS : [resolved, ...TECH_OPTIONS];
        const row = document.createElement("div");
        row.className = "dynamic-item-card tech-stack-row";
        row.style.cssText = "display:grid; grid-template-columns: 1.4fr 1fr 110px auto; gap:0.6rem; align-items:end; padding:0.65rem; margin-bottom:0;";
        row.innerHTML = `
            <div><label class="form-label">Technology</label><select class="form-control tech-name-select">${opts.map((t) => `<option value="${escapeHtml(t)}" ${t === resolved ? "selected" : ""}>${escapeHtml(t)}</option>`).join("")}</select></div>
            <div><label class="form-label">Proficiency</label><select class="form-control tech-level-select">${PROF_LEVELS.map((l) => `<option value="${l}" ${l === (item.level || "Intermediate") ? "selected" : ""}>${l}</option>`).join("")}</select></div>
            <div><label class="form-label">Months</label><input type="number" min="0" max="240" class="form-control tech-exp-months" value="${escapeHtml(item.experienceMonths ?? 6)}"></div>
            <button type="button" class="btn btn-outline btn-small remove-row-btn" title="Remove"><i class="fa-solid fa-xmark"></i></button>
        `;
        row.querySelector(".tech-name-select").addEventListener("change", syncTechUniqueness);
        row.querySelector(".remove-row-btn").addEventListener("click", () => { row.remove(); syncTechUniqueness(); updateCompletion(); });
        list.appendChild(row);
        syncTechUniqueness();
    }

    function renderSoftSkills(soft = {}) {
        const grid = document.getElementById("soft-skills-grid");
        if (!grid) return;
        grid.innerHTML = "";
        SOFT_SKILLS.forEach(({ key, label }) => {
            const notAssessed = soft[`${key}_not_assessed`] === true;
            const val = notAssessed ? 75 : (soft[key] ?? 75);
            const card = document.createElement("div");
            card.className = "dynamic-item-card soft-skill-item";
            card.dataset.key = key;
            card.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;">
                    <label class="form-label" style="margin:0;">${escapeHtml(label)}</label>
                    <strong class="soft-val" style="font-size:0.78rem; color:#15803D;">${notAssessed ? "Not Assessed" : `${val}%`}</strong>
                </div>
                <input type="range" min="0" max="100" value="${val}" class="form-control soft-range" ${notAssessed ? "disabled" : ""}>
                <label style="display:inline-flex; align-items:center; gap:0.4rem; font-size:0.74rem; color:#64748B; margin-top:0.3rem; cursor:pointer;">
                    <input type="checkbox" class="soft-not-assessed" ${notAssessed ? "checked" : ""}> Not Assessed
                </label>
            `;
            const range = card.querySelector(".soft-range");
            const chk = card.querySelector(".soft-not-assessed");
            const badge = card.querySelector(".soft-val");
            const sync = () => {
                range.disabled = chk.checked;
                badge.textContent = chk.checked ? "Not Assessed" : `${range.value}%`;
                badge.style.color = chk.checked ? "#64748B" : "#15803D";
            };
            range.addEventListener("input", sync);
            chk.addEventListener("change", sync);
            grid.appendChild(card);
        });
    }

    function updateCounts() {
        const projs = collectProjects();
        const completed = projs.filter((p) => p.status === "Completed").length;
        const pb = document.getElementById("completed-projects-badge");
        if (pb) pb.textContent = `${completed} Completed`;
        const ints = collectInternships();
        const months = ints.reduce((s, i) => s + (Number(i.durationMonths) || 0), 0);
        const ib = document.getElementById("internship-months-badge");
        if (ib) ib.textContent = `${months} Months`;
    }

    function addProjectRow(item = {}) {
        const list = document.getElementById("projects-list");
        if (!list) return;
        const card = document.createElement("div");
        card.className = "dynamic-item-card project-item-card";
        card.style.cssText = "display:grid; grid-template-columns: 1.2fr 1fr 140px 1fr auto; gap:0.6rem; align-items:end; padding:0.65rem;";
        const cats = ["AI / ML", "Web Development", "App Development", "Data Science", "Cloud / DevOps", "Other"];
        card.innerHTML = `
            <div><label class="form-label">Project Name</label><input type="text" class="form-control proj-name" value="${escapeHtml(item.name || "")}" placeholder="e.g. Dron-AI"></div>
            <div><label class="form-label">Category</label><select class="form-control proj-category">${cats.map((c) => `<option ${c === item.category ? "selected" : ""}>${c}</option>`).join("")}</select></div>
            <div><label class="form-label">Status</label><select class="form-control proj-status"><option value="Completed" ${item.status !== "Ongoing" ? "selected" : ""}>Completed</option><option value="Ongoing" ${item.status === "Ongoing" ? "selected" : ""}>Ongoing</option></select></div>
            <div><label class="form-label">Tech Stack</label><input type="text" class="form-control proj-tech" value="${escapeHtml(item.techStack || "")}" placeholder="Python, XGBoost"></div>
            <button type="button" class="btn btn-outline btn-small remove-row-btn"><i class="fa-solid fa-xmark"></i></button>
        `;
        card.querySelector(".proj-status").addEventListener("change", updateCounts);
        card.querySelector(".remove-row-btn").addEventListener("click", () => { card.remove(); updateCounts(); updateCompletion(); });
        list.appendChild(card);
        updateCounts();
    }

    function addInternshipRow(item = {}) {
        const list = document.getElementById("internships-list");
        if (!list) return;
        const card = document.createElement("div");
        card.className = "dynamic-item-card internship-item-card";
        card.style.cssText = "display:grid; grid-template-columns: 1.2fr 1fr 120px auto; gap:0.6rem; align-items:end; padding:0.65rem;";
        card.innerHTML = `
            <div><label class="form-label">Organization</label><input type="text" class="form-control int-org" value="${escapeHtml(item.organization || "")}" placeholder="Company"></div>
            <div><label class="form-label">Role</label><input type="text" class="form-control int-role" value="${escapeHtml(item.role || "")}" placeholder="SWE Intern"></div>
            <div><label class="form-label">Months</label><input type="number" min="0" class="form-control int-duration" value="${escapeHtml(item.durationMonths ?? 2)}"></div>
            <button type="button" class="btn btn-outline btn-small remove-row-btn"><i class="fa-solid fa-xmark"></i></button>
        `;
        card.querySelector(".int-duration").addEventListener("input", updateCounts);
        card.querySelector(".remove-row-btn").addEventListener("click", () => { card.remove(); updateCounts(); updateCompletion(); });
        list.appendChild(card);
        updateCounts();
    }

    function renderCareerDomains(selected = []) {
        const grid = document.getElementById("career-domains-grid");
        if (!grid) return;
        const active = new Set(selected);
        grid.innerHTML = "";
        CAREER_DOMAINS.forEach((d) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = `chip-toggle-btn ${active.has(d) ? "active" : ""}`;
            btn.textContent = d;
            btn.dataset.domain = d;
            btn.addEventListener("click", () => { btn.classList.toggle("active"); updateCompletion(); });
            grid.appendChild(btn);
        });
    }

    function collectProjects() {
        return Array.from(document.querySelectorAll("#projects-list .project-item-card")).map((c) => ({
            name: c.querySelector(".proj-name")?.value.trim() || "",
            category: c.querySelector(".proj-category")?.value || "Other",
            status: c.querySelector(".proj-status")?.value || "Completed",
            techStack: c.querySelector(".proj-tech")?.value.trim() || "",
        })).filter((p) => p.name);
    }

    function collectInternships() {
        return Array.from(document.querySelectorAll("#internships-list .internship-item-card")).map((c) => ({
            organization: c.querySelector(".int-org")?.value.trim() || "",
            role: c.querySelector(".int-role")?.value.trim() || "",
            durationMonths: Number(c.querySelector(".int-duration")?.value) || 0,
        })).filter((i) => i.organization || i.role);
    }

    function collectProfile() {
        const base = typeof getStudentProfile === "function" ? getStudentProfile() : {};
        const val = (id) => document.getElementById(id)?.value ?? "";
        const numOrNull = (id) => val(id) === "" ? null : Number(val(id));
        const techStack = Array.from(document.querySelectorAll("#tech-stack-list .tech-stack-row")).map((r) => ({
            name: r.querySelector(".tech-name-select")?.value || "Python",
            level: r.querySelector(".tech-level-select")?.value || "Intermediate",
            experienceMonths: Number(r.querySelector(".tech-exp-months")?.value) || 0,
        }));
        const softSkills = {};
        document.querySelectorAll("#soft-skills-grid .soft-skill-item").forEach((c) => {
            const k = c.dataset.key;
            const na = c.querySelector(".soft-not-assessed")?.checked;
            softSkills[`${k}_not_assessed`] = Boolean(na);
            softSkills[k] = na ? null : Number(c.querySelector(".soft-range")?.value);
        });
        const projects = collectProjects();
        const internships = collectInternships();
        const completedProjects = projects.filter((p) => p.status === "Completed").length;
        const intMonths = internships.reduce((s, i) => s + (Number(i.durationMonths) || 0), 0);

        return {
            ...base,
            fullName: val("input-full-name").trim(),
            branch: val("input-branch").trim(),
            currentSem: val("input-sem"),
            cohortYear: numOrNull("input-cohort"),
            tenthPct: numOrNull("input-tenth"),
            twelfthPct: numOrNull("input-twelfth"),
            diplomaPct: numOrNull("input-diploma"),
            cgpa: numOrNull("input-cgpa"),
            attendancePct: numOrNull("input-attendance"),
            activeBacklogs: numOrNull("input-backlogs") ?? 0,
            problemsSolved: numOrNull("input-dsa-solved") ?? 0,
            cpExperience: val("input-cp-exp"),
            techStack,
            technicalSkills: techStack.map((t) => t.name),
            softSkills,
            projects,
            projectsCount: projects.length ? completedProjects : (base.projectsCount ?? 0),
            internships,
            internshipsCount: internships.length,
            internshipMonths: intMonths,
            certificationsCount: numOrNull("input-certifications") ?? 0,
            telemetryConsent: Boolean(document.getElementById("input-telemetry-consent")?.checked),
            githubUrl: val("input-github").trim(),
            leetcodeUrl: val("input-leetcode").trim(),
            codeforcesUrl: val("input-codeforces").trim(),
            codechefUrl: val("input-codechef").trim(),
            gfgUrl: val("input-gfg").trim(),
            kaggleUrl: val("input-kaggle").trim(),
            learningHabits: { ...(base.learningHabits || {}), dailyStudyHours: numOrNull("input-study-hours") },
            careerPreferences: {
                ...(base.careerPreferences || {}),
                domains: Array.from(document.querySelectorAll("#career-domains-grid .chip-toggle-btn.active")).map((b) => b.dataset.domain),
                preferredRole: val("input-pref-role").trim(),
                workMode: val("input-work-mode"),
            },
            assessments: assessmentsState,
            profileUpdatedAt: new Date().toISOString(),
        };
    }

    function updateCompletion() {
        const p = collectProfile();
        let pct = 0;
        if (p.fullName) pct += 15;
        if (p.branch) pct += 10;
        if (p.cgpa !== null && p.attendancePct !== null) pct += 25;
        if (p.techStack.length > 0) pct += 20;
        if (p.projects.length > 0 || p.projectsCount > 0) pct += 10;
        if (p.githubUrl || p.leetcodeUrl) pct += 10;
        if (p.careerPreferences.domains.length > 0) pct += 10;
        const bar = document.getElementById("profile-completion-bar");
        const lbl = document.getElementById("profile-completion-pct");
        if (bar) bar.style.width = `${Math.min(100, pct)}%`;
        if (lbl) lbl.textContent = `${Math.min(100, pct)}%`;
    }

    function hydrate() {
        const p = typeof getStudentProfile === "function" ? getStudentProfile() : {};
        const setVal = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined && v !== null) el.value = v; };
        setVal("input-full-name", p.fullName);
        setVal("input-branch", p.branch);
        setVal("input-sem", p.currentSem || "Semester 6");
        setVal("input-cohort", p.cohortYear || 2026);
        setVal("input-tenth", p.tenthPct);
        setVal("input-twelfth", p.twelfthPct);
        setVal("input-diploma", p.diplomaPct);
        setVal("input-cgpa", p.cgpa);
        setVal("input-attendance", p.attendancePct);
        setVal("input-backlogs", p.activeBacklogs ?? 0);
        setVal("input-dsa-solved", p.problemsSolved ?? 240);
        setVal("input-cp-exp", p.cpExperience || "Intermediate (6-18 months)");
        setVal("input-certifications", p.certificationsCount ?? 3);
        setVal("input-github", p.githubUrl);
        setVal("input-leetcode", p.leetcodeUrl);
        setVal("input-codeforces", p.codeforcesUrl);
        setVal("input-codechef", p.codechefUrl);
        setVal("input-gfg", p.gfgUrl);
        setVal("input-kaggle", p.kaggleUrl);
        setVal("input-pref-role", p.careerPreferences?.preferredRole);
        setVal("input-work-mode", p.careerPreferences?.workMode || "Hybrid");
        setVal("input-study-hours", p.learningHabits?.dailyStudyHours);
        if (p.assessments) assessmentsState = { ...assessmentsState, ...p.assessments };

        const tList = document.getElementById("tech-stack-list");
        if (tList) {
            tList.innerHTML = "";
            const initTech = Array.isArray(p.techStack) && p.techStack.length
                ? p.techStack
                : [{ name: "Python", level: "Advanced", experienceMonths: 18 }, { name: "C++", level: "Intermediate", experienceMonths: 12 }];
            initTech.forEach(addTechRow);
        }
        renderSoftSkills(p.softSkills || {});
        const pList = document.getElementById("projects-list");
        if (pList) { pList.innerHTML = ""; (p.projects || []).forEach(addProjectRow); }
        const iList = document.getElementById("internships-list");
        if (iList) { iList.innerHTML = ""; (p.internships || []).forEach(addInternshipRow); }
        renderCareerDomains(p.careerPreferences?.domains || []);
        const rs = document.getElementById("resume-file-status");
        if (rs && p.resumeName) rs.textContent = `Uploaded: ${p.resumeName}`;
        updateCompletion();
    }

    async function saveAndSync(p, runPredictions) {
        if (typeof saveStudentProfile === "function") saveStudentProfile(p);
        try {
            if (typeof syncProfileToBackend === "function") await syncProfileToBackend(p);
            if (typeof apiCall === "function") {
                await apiCall("/users/profile/intelligence", "PUT", {
                    diploma_pct: p.diplomaPct,
                    tech_stack: p.techStack,
                    cp_experience: p.cpExperience,
                    soft_skills: p.softSkills,
                    projects: p.projects,
                    internships: p.internships,
                    learning_habits: p.learningHabits,
                    career_preferences: p.careerPreferences,
                    assessments: p.assessments,
                    telemetry_consent: p.telemetryConsent,
                    resume_name: p.resumeName || "",
                }).catch(() => null);
                if (runPredictions) {
                    await Promise.allSettled([
                        apiCall("/predictions/placement", "POST"),
                        apiCall("/career/recommend", "POST", { top_k: 5 }),
                        apiCall("/metrics/sync-platforms", "POST", {
                            github_handle: p.githubUrl,
                            leetcode_username: p.leetcodeUrl,
                            codeforces_handle: p.codeforcesUrl,
                            codechef_handle: p.codechefUrl,
                            geeksforgeeks_handle: p.gfgUrl,
                            kaggle_handle: p.kaggleUrl,
                        }),
                    ]);
                }
            }
        } catch (err) {
            console.warn("Backend sync warning:", err);
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        hydrate();
        document.getElementById("btn-add-tech")?.addEventListener("click", () => addTechRow({}));
        document.getElementById("btn-add-custom-tech")?.addEventListener("click", () => {
            const inp = document.getElementById("tech-custom-input");
            const name = inp?.value.trim();
            if (!name) return;
            addTechRow({ name, level: "Intermediate" });
            inp.value = "";
        });
        document.getElementById("btn-add-project")?.addEventListener("click", () => addProjectRow({}));
        document.getElementById("btn-add-internship")?.addEventListener("click", () => addInternshipRow({}));
        document.getElementById("btn-skip-all-assessments")?.addEventListener("click", () => {
            Object.keys(assessmentsState).forEach((k) => { assessmentsState[k] = { status: "Skipped", score: null }; });
            const note = document.getElementById("assessments-summary-note");
            if (note) note.textContent = "All optional assessments marked Skipped (never blocks predictions).";
            showBanner("Optional assessments skipped.", false);
        });
        document.getElementById("input-resume")?.addEventListener("change", (e) => {
            const f = e.target.files?.[0];
            const rs = document.getElementById("resume-file-status");
            if (f && rs) {
                rs.textContent = `Selected: ${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`;
                const p = collectProfile();
                p.resumeName = f.name;
                if (typeof saveStudentProfile === "function") saveStudentProfile(p);
            }
        });
        document.getElementById("btn-refresh-telemetry")?.addEventListener("click", async () => {
            const consent = document.getElementById("input-telemetry-consent")?.checked;
            if (!consent) { showBanner("Please check the consent box first.", true); return; }
            const p = collectProfile();
            const st = document.getElementById("telemetry-sync-status");
            if (st) st.textContent = "Syncing...";
            try {
                const res = await apiCall("/metrics/sync-platforms", "POST", {
                    github_handle: p.githubUrl, leetcode_username: p.leetcodeUrl,
                    codeforces_handle: p.codeforcesUrl, codechef_handle: p.codechefUrl,
                    geeksforgeeks_handle: p.gfgUrl, kaggle_handle: p.kaggleUrl,
                });
                if (st) st.textContent = `Synced (${Object.keys(res.platforms || {}).join(", ") || "none"}) at ${new Date().toLocaleTimeString()}`;
            } catch {
                if (st) st.textContent = "Telemetry API unavailable; saved handles preserved.";
            }
        });
        document.getElementById("btn-save-draft")?.addEventListener("click", async () => {
            await saveAndSync(collectProfile(), false);
            showBanner("Draft saved!", false);
        });
        document.getElementById("btn-load-demo")?.addEventListener("click", () => {
            if (typeof saveStudentProfile === "function" && typeof DEFAULT_STUDENT_PROFILE !== "undefined") {
                saveStudentProfile(DEFAULT_STUDENT_PROFILE);
                hydrate();
                showBanner("Demo profile loaded.", false);
            }
        });
        document.getElementById("student-input-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const p = collectProfile();
            if (!p.fullName || !p.branch || p.cgpa === null || p.cgpa < 0 || p.cgpa > 10 || p.attendancePct === null || p.attendancePct < 0 || p.attendancePct > 100) {
                showBanner("Please enter valid Name, Branch, CGPA (0–10), and Attendance (0–100).", true);
                return;
            }
            const btn = document.getElementById("btn-submit-profile");
            if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Running ML...'; }
            await saveAndSync(p, true);
            window.location.href = "dashboard.html";
        });
    });
})();
