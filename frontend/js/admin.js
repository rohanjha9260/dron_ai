(() => {
    const API_BASE = window.location.origin.includes("5000")
        ? "/api/admin"
        : "http://127.0.0.1:5000/api/admin";
    const TOKEN_KEY = "dron_admin_token";

    let studentsCache = [];
    let shortlistCache = [];

    const $ = (id) => document.getElementById(id);

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function showToast(msg) {
        const el = $("toast");
        el.textContent = msg;
        el.classList.remove("hidden");
        setTimeout(() => el.classList.add("hidden"), 3000);
    }

    function getToken() {
        return localStorage.getItem(TOKEN_KEY) || "";
    }

    async function apiFetch(path, options = {}) {
        const headers = { ...(options.headers || {}) };
        const token = getToken();
        if (token) headers.Authorization = `Bearer ${token}`;
        if (options.body && !headers["Content-Type"]) {
            headers["Content-Type"] = "application/json";
        }
        const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.error || data.message || `Request failed (${res.status})`);
        }
        return data;
    }

    // ── Auth & Boot ────────────────────────────────────────────────────────
    async function checkSession() {
        if (!getToken()) {
            $("loginGate").classList.remove("hidden");
            $("adminShell").classList.add("hidden");
            return;
        }
        try {
            const me = await apiFetch("/auth/me");
            const user = me.admin || me.user || {};
            $("adminUserPill").textContent = `${user.full_name || "Admin"} (${user.email || ""})`;
            $("loginGate").classList.add("hidden");
            $("adminShell").classList.remove("hidden");
            await loadOverview();
        } catch {
            localStorage.removeItem(TOKEN_KEY);
            $("loginGate").classList.remove("hidden");
            $("adminShell").classList.add("hidden");
        }
    }

    $("adminLoginForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        $("loginError").classList.add("hidden");
        try {
            const data = await apiFetch("/auth/login", {
                method: "POST",
                body: JSON.stringify({
                    email: $("loginEmail").value.trim(),
                    password: $("loginPassword").value,
                }),
            });
            localStorage.setItem(TOKEN_KEY, data.access_token || data.token);
            await checkSession();
        } catch (err) {
            $("loginError").textContent = err.message;
            $("loginError").classList.remove("hidden");
        }
    });

    $("logoutBtn").addEventListener("click", () => {
        localStorage.removeItem(TOKEN_KEY);
        checkSession();
    });

    // ── Tabs ───────────────────────────────────────────────────────────────
    document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
            document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
            btn.classList.add("active");
            const tab = btn.dataset.tab;
            $(`tab-${tab}`).classList.remove("hidden");
            if (tab === "overview") await loadOverview();
            if (tab === "students") await loadStudents();
            if (tab === "announcements") await loadAnnouncements();
            if (tab === "audit") await loadAuditLogs();
        });
    });

    // ── Overview ───────────────────────────────────────────────────────────
    async function loadOverview() {
        try {
            const [ov, an] = await Promise.all([
                apiFetch("/overview"),
                apiFetch("/analytics").catch(() => ({})),
            ]);
            const kpis = ov.kpis || ov;
            $("overviewKpis").innerHTML = `
                <div class="kpi-card dark">
                    <div class="kpi-label">Total Students</div>
                    <div class="kpi-value">${escapeHtml(kpis.total_students ?? 0)}</div>
                    <div class="kpi-sub">Active cohort</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Avg Readiness</div>
                    <div class="kpi-value">${escapeHtml(kpis.avg_readiness_pct ?? 0)}%</div>
                    <div class="kpi-sub">XGBoost predicted</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Placed Students</div>
                    <div class="kpi-value">${escapeHtml(kpis.placed_students ?? 0)}</div>
                    <div class="kpi-sub">Placement Cell</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">High Risk</div>
                    <div class="kpi-value">${escapeHtml(kpis.at_risk_students ?? 0)}</div>
                    <div class="kpi-sub">Needs mentoring</div>
                </div>
            `;
            const tiers = an.readiness_tiers || {};
            $("analyticsSummary").innerHTML = Object.entries(tiers)
                .map(([k, v]) => `<div class="kpi-card"><div class="kpi-label">${escapeHtml(k)}</div><div class="kpi-value">${escapeHtml(v)}</div></div>`)
                .join("") || `<p style="color:#64748B;font-size:13px;">Run assessments to populate tier analytics.</p>`;
        } catch (err) {
            showToast(err.message);
        }
    }
    $("refreshOverviewBtn").addEventListener("click", loadOverview);

    // ── Students & Placement ───────────────────────────────────────────────
    async function loadStudents() {
        try {
            const data = await apiFetch("/students?per_page=200");
            studentsCache = data.students || [];
            renderStudents();
        } catch (err) {
            showToast(err.message);
        }
    }

    function renderStudents() {
        const q = $("studentSearch").value.trim().toLowerCase();
        const pf = $("placementFilter").value;
        const rows = studentsCache.filter((item) => {
            const u = item.user || item;
            const matchQ = !q || (u.full_name || "").toLowerCase().includes(q) || (u.email || "").toLowerCase().includes(q);
            const matchP = !pf || (u.placement_status || "Unplaced") === pf;
            return matchQ && matchP;
        });

        $("studentsTableBody").innerHTML = rows.map((item) => {
            const u = item.user || item;
            const acad = item.latest_academic || {};
            const pred = item.latest_prediction || {};
            const prob = pred.placement_probability != null ? `${Math.round(pred.placement_probability * 100)}%` : "—";
            const status = u.placement_status || "Unplaced";
            const badgeCls = status === "Placed" ? "" : status === "Interviewing" ? "warn" : "neutral";
            return `
                <tr>
                    <td>#${escapeHtml(u.student_id)}</td>
                    <td><strong>${escapeHtml(u.full_name)}</strong><br><small style="color:#64748B;">${escapeHtml(u.email)}</small></td>
                    <td>${escapeHtml(u.academic_branch || "—")}</td>
                    <td>${escapeHtml(acad.cgpa ?? "—")}</td>
                    <td>${escapeHtml(prob)}</td>
                    <td><span class="badge ${badgeCls}">${escapeHtml(status)}</span>${u.placed_company ? `<br><small>${escapeHtml(u.placed_company)} (${escapeHtml(u.placed_package_lpa || 0)} LPA)</small>` : ""}</td>
                    <td>
                        <button class="btn btn-outline btn-sm" onclick="window.__adminManageStudent(${Number(u.student_id)})">Manage</button>
                    </td>
                </tr>
            `;
        }).join("") || `<tr><td colspan="7" style="text-align:center;color:#64748B;">No students found.</td></tr>`;
    }

    $("studentSearch").addEventListener("input", renderStudents);
    $("placementFilter").addEventListener("change", renderStudents);

    window.__adminManageStudent = async (studentId) => {
        const item = studentsCache.find((s) => (s.user || s).student_id === studentId);
        if (!item) return;
        const u = item.user || item;
        $("modalTitle").textContent = `${u.full_name} — Placement & Mentor Notes`;
        $("modalBody").innerHTML = `
            <div class="form-grid">
                <div class="form-group">
                    <label>Placement Status</label>
                    <select id="mPlaceStatus">
                        <option value="Unplaced" ${u.placement_status === "Unplaced" ? "selected" : ""}>Unplaced</option>
                        <option value="Interviewing" ${u.placement_status === "Interviewing" ? "selected" : ""}>Interviewing</option>
                        <option value="Placed" ${u.placement_status === "Placed" ? "selected" : ""}>Placed</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Company</label>
                    <input id="mPlaceCompany" value="${escapeHtml(u.placed_company || "")}" placeholder="e.g. Google" />
                </div>
                <div class="form-group">
                    <label>Package (LPA)</label>
                    <input id="mPlacePkg" type="number" step="0.1" value="${escapeHtml(u.placed_package_lpa ?? "")}" />
                </div>
            </div>
            <div class="toolbar" style="margin-bottom:18px;">
                <button id="mSavePlaceBtn" class="btn btn-primary btn-sm">Save Placement</button>
                <button id="mPrintBtn" class="btn btn-outline btn-sm">Print Report</button>
            </div>
            <hr style="border:none;border-top:1px solid #E5E7EB;margin:14px 0;" />
            <h4 style="margin-bottom:8px;">Mentor Notes</h4>
            <div class="form-group">
                <textarea id="mNoteText" rows="2" placeholder="Add intervention or mentoring note..."></textarea>
            </div>
            <button id="mAddNoteBtn" class="btn btn-outline btn-sm" style="margin-bottom:12px;">Add Note</button>
            <div id="mNotesList" style="font-size:13px;color:#374151;">Loading notes...</div>
        `;
        $("studentModal").classList.remove("hidden");

        $("mSavePlaceBtn").onclick = async () => {
            try {
                await apiFetch(`/students/${studentId}`, {
                    method: "PUT",
                    body: JSON.stringify({
                        placement_status: $("mPlaceStatus").value,
                        placed_company: $("mPlaceCompany").value.trim() || null,
                        placed_package_lpa: $("mPlacePkg").value ? Number($("mPlacePkg").value) : null,
                    }),
                });
                showToast("Placement status updated");
                await loadStudents();
            } catch (err) {
                showToast(err.message);
            }
        };

        $("mPrintBtn").onclick = () => window.print();

        async function refreshNotes() {
            try {
                const res = await apiFetch(`/students/${studentId}/notes`);
                const notes = res.notes || [];
                $("mNotesList").innerHTML = notes.map((n) => `
                    <div style="padding:8px;border:1px solid #E5E7EB;border-radius:8px;margin-bottom:8px;">
                        <div>${escapeHtml(n.note)}</div>
                        <small style="color:#64748B;">${escapeHtml(n.category || "general")} • ${escapeHtml(n.created_at || "")}</small>
                    </div>
                `).join("") || `<p style="color:#64748B;">No mentor notes yet.</p>`;
            } catch {
                $("mNotesList").textContent = "Unable to load notes.";
            }
        }
        await refreshNotes();

        $("mAddNoteBtn").onclick = async () => {
            const note = $("mNoteText").value.trim();
            if (!note) return;
            try {
                await apiFetch(`/students/${studentId}/notes`, {
                    method: "POST",
                    body: JSON.stringify({ note, category: "intervention" }),
                });
                $("mNoteText").value = "";
                showToast("Mentor note added");
                await refreshNotes();
            } catch (err) {
                showToast(err.message);
            }
        };
    };

    $("closeModalBtn").addEventListener("click", () => $("studentModal").classList.add("hidden"));

    $("openAddStudentBtn").addEventListener("click", () => {
        $("modalTitle").textContent = "Add New Student";
        $("modalBody").innerHTML = `
            <div class="form-group"><label>Full Name</label><input id="newStuName" required /></div>
            <div class="form-group"><label>Email</label><input id="newStuEmail" type="email" required /></div>
            <div class="form-group"><label>Password</label><input id="newStuPass" type="password" value="Student@123" /></div>
            <div class="form-group"><label>Branch</label><input id="newStuBranch" value="Computer Science & Engineering" /></div>
            <div class="form-group"><label>Cohort Year</label><input id="newStuCohort" type="number" value="2026" /></div>
            <button id="createStuBtn" class="btn btn-primary">Create Student</button>
        `;
        $("studentModal").classList.remove("hidden");
        $("createStuBtn").onclick = async () => {
            try {
                await apiFetch("/students", {
                    method: "POST",
                    body: JSON.stringify({
                        full_name: $("newStuName").value.trim(),
                        email: $("newStuEmail").value.trim(),
                        password: $("newStuPass").value,
                        academic_branch: $("newStuBranch").value.trim(),
                        cohort_year: Number($("newStuCohort").value),
                    }),
                });
                $("studentModal").classList.add("hidden");
                showToast("Student created");
                await loadStudents();
            } catch (err) {
                showToast(err.message);
            }
        };
    });

    function downloadCsv(filename, rows) {
        const csv = rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
        const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
    }

    $("exportBatchCsvBtn").addEventListener("click", () => {
        const header = ["ID", "Name", "Email", "Branch", "CGPA", "Placement Status", "Company", "LPA"];
        const rows = studentsCache.map((item) => {
            const u = item.user || item;
            const acad = item.latest_academic || {};
            return [u.student_id, u.full_name, u.email, u.academic_branch, acad.cgpa ?? "", u.placement_status || "Unplaced", u.placed_company || "", u.placed_package_lpa ?? ""];
        });
        downloadCsv("dron_ai_students_batch.csv", [header, ...rows]);
    });

    // ── Bulk Operations ────────────────────────────────────────────────────
    $("runBulkImportBtn").addEventListener("click", async () => {
        const raw = $("bulkCsvInput").value.trim();
        if (!raw) return showToast("Paste CSV rows first");
        const lines = raw.split(/\r?\n/).filter(Boolean);
        const headers = lines[0].split(",").map((h) => h.trim());
        const students = lines.slice(1).map((line) => {
            const cols = line.split(",").map((c) => c.trim());
            const obj = {};
            headers.forEach((h, i) => { obj[h] = cols[i] ?? ""; });
            return obj;
        });
        try {
            const res = await apiFetch("/students/bulk-import", {
                method: "POST",
                body: JSON.stringify({ students }),
            });
            $("bulkResultBox").textContent = JSON.stringify(res, null, 2);
            $("bulkResultBox").classList.remove("hidden");
            showToast(`Imported ${res.created_count} student(s)`);
        } catch (err) {
            showToast(err.message);
        }
    });

    $("runBulkAssessBtn").addEventListener("click", async () => {
        try {
            const res = await apiFetch("/predictions/bulk-run", { method: "POST", body: JSON.stringify({}) });
            $("bulkResultBox").textContent = JSON.stringify(res, null, 2);
            $("bulkResultBox").classList.remove("hidden");
            showToast(`Assessed ${res.processed_count} student(s)`);
        } catch (err) {
            showToast(err.message);
        }
    });

    // ── Company Shortlister ────────────────────────────────────────────────
    $("runShortlistBtn").addEventListener("click", async () => {
        try {
            const res = await apiFetch("/shortlist", {
                method: "POST",
                body: JSON.stringify({
                    min_cgpa: Number($("slMinCgpa").value || 0),
                    max_backlogs: Number($("slMaxBacklogs").value || 0),
                    min_readiness_pct: Number($("slMinProb").value || 0),
                }),
            });
            shortlistCache = res.eligible_students || [];
            $("shortlistTableBody").innerHTML = shortlistCache.map((s) => `
                <tr>
                    <td>${escapeHtml(s.full_name)}</td>
                    <td>${escapeHtml(s.email)}</td>
                    <td>${escapeHtml(s.academic_branch || "—")}</td>
                    <td>${escapeHtml(s.cgpa ?? "—")}</td>
                    <td>${escapeHtml(s.active_backlogs ?? 0)}</td>
                    <td>${escapeHtml(s.readiness_pct ?? "—")}%</td>
                </tr>
            `).join("") || `<tr><td colspan="6" style="text-align:center;color:#64748B;">No eligible students matched.</td></tr>`;
        } catch (err) {
            showToast(err.message);
        }
    });

    $("exportShortlistCsvBtn").addEventListener("click", () => {
        const header = ["Name", "Email", "Branch", "CGPA", "Backlogs", "Readiness %"];
        const rows = shortlistCache.map((s) => [s.full_name, s.email, s.academic_branch, s.cgpa, s.active_backlogs, s.readiness_pct]);
        downloadCsv("dron_ai_shortlist.csv", [header, ...rows]);
    });

    // ── Announcements ──────────────────────────────────────────────────────
    async function loadAnnouncements() {
        try {
            const res = await apiFetch("/announcements");
            const list = res.announcements || [];
            $("announcementsList").innerHTML = list.map((a) => `
                <div style="padding:12px;border:1px solid #E5E7EB;border-radius:10px;margin-bottom:10px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <strong>${escapeHtml(a.title)}</strong>
                        <span class="badge ${a.priority === "urgent" ? "danger" : a.priority === "high" ? "warn" : ""}">${escapeHtml(a.priority || "normal")}</span>
                    </div>
                    <p style="font-size:13px;color:#475569;margin-top:6px;">${escapeHtml(a.message)}</p>
                </div>
            `).join("") || `<p style="color:#64748B;font-size:13px;">No announcements yet.</p>`;
        } catch (err) {
            showToast(err.message);
        }
    }

    $("publishAnnBtn").addEventListener("click", async () => {
        try {
            await apiFetch("/announcements", {
                method: "POST",
                body: JSON.stringify({
                    title: $("annTitle").value.trim(),
                    priority: $("annPriority").value,
                    message: $("annMessage").value.trim(),
                }),
            });
            $("annTitle").value = "";
            $("annMessage").value = "";
            showToast("Announcement published");
            await loadAnnouncements();
        } catch (err) {
            showToast(err.message);
        }
    });

    // ── Audit Logs ─────────────────────────────────────────────────────────
    async function loadAuditLogs() {
        try {
            const res = await apiFetch("/audit-logs");
            const logs = res.logs || [];
            $("auditLogsBody").innerHTML = logs.map((l) => `
                <tr>
                    <td>${escapeHtml(l.created_at || "")}</td>
                    <td>${escapeHtml(l.admin_email || l.admin_id || "—")}</td>
                    <td><span class="badge neutral">${escapeHtml(l.action)}</span></td>
                    <td>${escapeHtml(l.target_type || "")} ${escapeHtml(l.target_id || "")}</td>
                </tr>
            `).join("") || `<tr><td colspan="4" style="text-align:center;color:#64748B;">No audit logs recorded.</td></tr>`;
        } catch (err) {
            showToast(err.message);
        }
    }
    $("refreshAuditBtn").addEventListener("click", loadAuditLogs);

    checkSession();
})();
