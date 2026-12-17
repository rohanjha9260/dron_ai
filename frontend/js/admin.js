/**
 * Dron-AI Admin Dashboard Controller
 *
 * Full-featured administrative console backed by Flask + SQLite REST APIs (/api/admin/*).
 * Zero localStorage database fallbacks; all student, academic, skill, prediction,
 * analytics, and configuration data is fetched from and persisted to the backend DB.
 */

(function () {
    "use strict";

    // ── Global State ──────────────────────────────────────────────────────────
    const state = {
        adminUser: null,
        activeView: "dashboard",
        activeAcadSubtab: "marks",
        studentsPage: 1,
        studentsPerPage: 15,
        allStudentsCache: [],
        selectedAcadStudentId: null,
        selectedAcadDetail: null,
        editingSkillTags: [],
        editingCertifications: [],
        editingSubjects: [],
        drawerStudentId: null,
        charts: {},
    };

    // ── Utilities ─────────────────────────────────────────────────────────────
    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function getInitials(name) {
        if (!name || typeof name !== "string") return "AD";
        const parts = name.trim().split(/\s+/).filter(Boolean);
        if (parts.length === 0) return "AD";
        if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }

    function formatDate(isoStr) {
        if (!isoStr) return "--";
        const d = new Date(isoStr);
        if (Number.isNaN(d.getTime())) return "--";
        return d.toLocaleDateString("en-US", {
            month: "short",
            day: "numeric",
            year: "numeric",
        });
    }

    function formatDateTime(isoStr) {
        if (!isoStr) return "--";
        const d = new Date(isoStr);
        if (Number.isNaN(d.getTime())) return "--";
        return d.toLocaleString("en-US", {
            month: "short",
            day: "numeric",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    function tierBadgeClass(tier) {
        if (!tier) return "badge-neutral";
        if (tier === "Highly Prepared") return "badge-success";
        if (tier === "Prepared") return "badge-info";
        if (tier === "Needs Improvement") return "badge-warning";
        if (tier.includes("High Risk")) return "badge-danger";
        return "badge-neutral";
    }

    function showToast(message, type = "success") {
        const toast = document.getElementById("admin-toast");
        if (!toast) return;
        const iconHtml =
            type === "error"
                ? '<i class="fa-solid fa-circle-exclamation toast-icon" style="color:#EF4444;"></i>'
                : '<i class="fa-solid fa-circle-check toast-icon" style="color:#22C55E;"></i>';
        toast.innerHTML = `${iconHtml}<span>${escapeHtml(message)}</span>`;
        toast.classList.add("show");
        clearTimeout(toast._hideTimer);
        toast._hideTimer = setTimeout(() => {
            toast.classList.remove("show");
        }, 3200);
    }

    function destroyChart(key) {
        if (state.charts[key]) {
            state.charts[key].destroy();
            delete state.charts[key];
        }
    }

    // ── Auth Gate & Session Boot ──────────────────────────────────────────────
    function showAuthGate(errorMsg = "") {
        document.getElementById("admin-auth-gate").classList.remove("admin-hidden");
        document.getElementById("admin-app-shell").classList.add("admin-hidden");
        const errBox = document.getElementById("admin-login-error");
        const errText = document.getElementById("admin-login-error-text");
        if (errorMsg && errBox && errText) {
            errText.textContent = errorMsg;
            errBox.style.display = "flex";
        } else if (errBox) {
            errBox.style.display = "none";
        }
    }

    function showAdminShell(adminUser) {
        state.adminUser = adminUser;
        document.getElementById("admin-auth-gate").classList.add("admin-hidden");
        document.getElementById("admin-app-shell").classList.remove("admin-hidden");

        document.getElementById("admin-sidebar-name").textContent = adminUser.full_name || "Administrator";
        document.getElementById("admin-sidebar-email").textContent = adminUser.email || "";
        document.getElementById("admin-sidebar-avatar").textContent = getInitials(adminUser.full_name);
    }

    window.addEventListener("dron:admin-unauthorized", () => {
        showAuthGate("Session expired. Please sign in again.");
    });

    async function verifyAdminSession() {
        const params = new URLSearchParams(window.location.search);
        if (params.get("reauth") === "1") {
            if (typeof clearToken === "function") {
                clearToken();
            } else {
                localStorage.removeItem("dron_ai_token");
            }
            localStorage.removeItem("dron_user_role");
            window.history.replaceState({}, document.title, window.location.pathname);
            showAuthGate("Please enter your administrator credentials to continue.");
            return false;
        }
        const token = typeof getToken === "function" ? getToken() : localStorage.getItem("dron_ai_token");
        if (!token) {
            showAuthGate();
            return false;
        }
        try {
            const adminUser = await apiRequest("/admin/auth/me", { method: "GET" });
            if (!adminUser || (adminUser.role || "").toLowerCase() !== "admin") {
                showAuthGate("Admin privileges required. Please sign in with an administrator account.");
                return false;
            }
            showAdminShell(adminUser);
            await bootstrapAdminWorkspace();
            return true;
        } catch (err) {
            showAuthGate();
            return false;
        }
    }

    async function bootstrapAdminWorkspace() {
        await Promise.all([
            loadOverviewView(),
            refreshStudentDropdownCache(),
            loadSettingsMetadataOnly(),
        ]);
    }

    async function loadSettingsMetadataOnly() {
        try {
            const res = await apiRequest("/admin/settings", { method: "GET" });
            const settings = res.settings || {};
            const inst = settings.institution_name || "Dron-AI Career Intelligence Cell";
            const year = settings.academic_year || "2025-2026";
            const heading = document.getElementById("overview-institution-heading");
            const cycle = document.getElementById("admin-cycle-badge");
            if (heading) heading.textContent = inst;
            if (cycle) cycle.textContent = `Cycle: ${year}`;
        } catch (_) {
            // Non-fatal metadata fetch
        }
    }

    // ── View & Tab Switching ──────────────────────────────────────────────────
    const VIEW_TITLES = {
        dashboard: 'Dashboard <span>Overview</span>',
        students: 'Student <span>Management</span>',
        academics: 'Academics, Skills &amp; <span>Predictions</span>',
        analytics: 'Student <span>Analytics</span>',
        settings: 'Platform <span>Settings</span>',
    };

    function switchAdminView(viewName) {
        if (!VIEW_TITLES[viewName]) return;
        state.activeView = viewName;

        document.querySelectorAll(".app-sidebar .nav-item[data-view]").forEach((btn) => {
            btn.classList.toggle("active", btn.getAttribute("data-view") === viewName);
        });
        document.querySelectorAll(".admin-view").forEach((sec) => {
            sec.classList.toggle("active", sec.id === `view-${viewName}`);
        });

        const titleEl = document.getElementById("admin-topbar-title");
        if (titleEl) titleEl.innerHTML = VIEW_TITLES[viewName];

        // Close mobile sidebar drawer if open
        document.getElementById("admin-sidebar")?.classList.remove("open");

        // Load data fresh from DB for active view
        if (viewName === "dashboard") loadOverviewView();
        else if (viewName === "students") loadStudentsView();
        else if (viewName === "academics") loadAcademicsView();
        else if (viewName === "analytics") loadAnalyticsView();
        else if (viewName === "settings") loadSettingsView();
    }

    function switchAcademicsSubtab(subtab) {
        state.activeAcadSubtab = subtab;
        const map = {
            marks: "academics-marks",
            skills: "academics-skills",
            predictions: "academics-predictions",
        };
        const target = map[subtab] || subtab;

        document.querySelectorAll(".admin-subtab-btn[data-subtab]").forEach((btn) => {
            btn.classList.toggle("active", btn.getAttribute("data-subtab") === target);
        });
        document.querySelectorAll("#view-academics .admin-subpane").forEach((pane) => {
            pane.classList.toggle("active", pane.id === `subpane-${target}`);
        });

        if (target === "academics-predictions") {
            loadPredictionsRecords();
        }
    }

    window.switchAdminView = switchAdminView;
    window.openAcademicsTab = function (subtab, studentId = null) {
        switchAdminView("academics");
        if (studentId) {
            state.selectedAcadStudentId = Number(studentId);
            const sel = document.getElementById("acad-student-select");
            if (sel) sel.value = String(studentId);
            loadSelectedStudentForAcademics(Number(studentId));
        }
        switchAcademicsSubtab(subtab || "marks");
    };

    // ── VIEW 1: Dashboard Overview ────────────────────────────────────────────
    async function loadOverviewView() {
        try {
            const data = await apiRequest("/admin/overview", { method: "GET" });
            const kpis = data.kpis || {};

            document.getElementById("kpi-total-students").textContent = String(kpis.total_students ?? 0);
            document.getElementById("kpi-active-users").textContent = String(kpis.active_users ?? 0);
            document.getElementById("kpi-total-assessments").textContent = String(kpis.total_assessments ?? 0);
            document.getElementById("kpi-avg-cgpa").textContent = Number(kpis.average_cgpa ?? 0).toFixed(2);
            document.getElementById("kpi-readiness-subtext").innerHTML =
                `<i class="fa-solid fa-chart-line"></i> Avg Readiness: ${Number(kpis.average_readiness ?? 0).toFixed(1)}%`;
            document.getElementById("kpi-active-subtext").innerHTML =
                `<i class="fa-solid fa-circle-check"></i> ${kpis.recently_active_30d ?? 0} active in 30d`;

            renderOverviewCharts(data);
            renderOverviewRecentStudents(data.recent_registrations || []);
            renderOverviewRecentPredictions(data.recent_predictions || []);
        } catch (err) {
            showToast(`Failed to load overview: ${err.message}`, "error");
        }
    }

    function renderOverviewCharts(data) {
        if (typeof Chart === "undefined") return;

        // 1. CGPA Distribution Bar Chart
        const cgpaCtx = document.getElementById("overviewCgpaChart");
        if (cgpaCtx) {
            destroyChart("overviewCgpa");
            const dist = data.cgpa_distribution || {};
            state.charts.overviewCgpa = new Chart(cgpaCtx, {
                type: "bar",
                data: {
                    labels: Object.keys(dist),
                    datasets: [
                        {
                            label: "Students",
                            data: Object.values(dist),
                            backgroundColor: ["#16A34A", "#22C55E", "#4ADE80", "#F59E0B", "#EF4444"],
                            borderRadius: 8,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: {
                        y: { beginAtZero: true, ticks: { stepSize: 1, color: "#64748B" }, grid: { color: "#F1F5F9" } },
                        x: { ticks: { color: "#334155" }, grid: { display: false } },
                    },
                },
            });
        }

        // 2. Readiness Tier Doughnut
        const tierCtx = document.getElementById("overviewReadinessChart");
        if (tierCtx) {
            destroyChart("overviewReadiness");
            const rDist = data.readiness_distribution || {};
            state.charts.overviewReadiness = new Chart(tierCtx, {
                type: "doughnut",
                data: {
                    labels: Object.keys(rDist),
                    datasets: [
                        {
                            data: Object.values(rDist),
                            backgroundColor: ["#16A34A", "#0284C7", "#F59E0B", "#EF4444", "#CBD5E1"],
                            borderWidth: 2,
                            borderColor: "#FFFFFF",
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "65%",
                    plugins: {
                        legend: { position: "right", labels: { boxWidth: 12, color: "#334155", font: { size: 11 } } },
                    },
                },
            });
        }
    }

    function renderOverviewRecentStudents(rows) {
        const tbody = document.getElementById("overview-recent-students-body");
        if (!tbody) return;
        if (!rows.length) {
            tbody.innerHTML = '<tr><td colspan="4" class="admin-empty-state">No registered students yet.</td></tr>';
            return;
        }
        tbody.innerHTML = rows
            .map(
                (s) => `
            <tr style="cursor:pointer;" onclick="openStudentDrawer(${s.student_id})">
                <td>
                    <div class="student-cell">
                        <div class="student-avatar-sm">${escapeHtml(getInitials(s.full_name))}</div>
                        <div>
                            <div class="student-cell-name">${escapeHtml(s.full_name)}</div>
                            <div class="student-cell-sub">${escapeHtml(s.email)}</div>
                        </div>
                    </div>
                </td>
                <td>${escapeHtml(s.academic_branch || "Unassigned")}</td>
                <td><strong style="font-family:var(--font-mono); color:#16A34A;">${s.latest_cgpa !== null ? Number(s.latest_cgpa).toFixed(2) : "--"}</strong></td>
                <td>${escapeHtml(formatDate(s.created_at))}</td>
            </tr>`
            )
            .join("");
    }

    function renderOverviewRecentPredictions(rows) {
        const tbody = document.getElementById("overview-recent-predictions-body");
        if (!tbody) return;
        if (!rows.length) {
            tbody.innerHTML = '<tr><td colspan="4" class="admin-empty-state">No prediction assessments recorded yet.</td></tr>';
            return;
        }
        tbody.innerHTML = rows
            .map((p) => {
                const topRole =
                    (p.career_matches && p.career_matches[0] && p.career_matches[0].career) ||
                    p.target_career_path ||
                    "--";
                const prob =
                    p.placement_probability !== null && p.placement_probability !== undefined
                        ? `${Math.round(Number(p.placement_probability) * 100)}%`
                        : "--";
                return `
                <tr style="cursor:pointer;" onclick="openStudentDrawer(${p.student_id})">
                    <td>
                        <div class="student-cell-name">${escapeHtml(p.student_name)}</div>
                        <div class="student-cell-sub">${escapeHtml(p.student_email)}</div>
                    </td>
                    <td><strong>${escapeHtml(topRole)}</strong></td>
                    <td>
                        <span class="badge ${tierBadgeClass(p.readiness_tier)}">${escapeHtml(prob)} ${p.readiness_tier ? "&bull; " + escapeHtml(p.readiness_tier) : ""}</span>
                    </td>
                    <td>${escapeHtml(formatDate(p.created_at))}</td>
                </tr>`;
            })
            .join("");
    }

    // ── VIEW 2: Students Management ───────────────────────────────────────────
    async function refreshStudentDropdownCache() {
        try {
            const res = await apiRequest("/admin/students?per_page=100", { method: "GET" });
            state.allStudentsCache = res.students || [];
            populateAcadStudentSelector();
        } catch (_) {}
    }

    function populateAcadStudentSelector() {
        const sel = document.getElementById("acad-student-select");
        if (!sel) return;
        const prev = state.selectedAcadStudentId ? String(state.selectedAcadStudentId) : sel.value;
        sel.innerHTML =
            '<option value="">Select a student...</option>' +
            state.allStudentsCache
                .map(
                    (s) =>
                        `<option value="${s.student_id}">#${s.student_id} — ${escapeHtml(s.full_name)} (${escapeHtml(s.email)})</option>`
                )
                .join("");

        if (prev && state.allStudentsCache.some((s) => String(s.student_id) === String(prev))) {
            sel.value = prev;
            state.selectedAcadStudentId = Number(prev);
        } else if (state.allStudentsCache.length > 0 && !state.selectedAcadStudentId) {
            sel.value = String(state.allStudentsCache[0].student_id);
            state.selectedAcadStudentId = state.allStudentsCache[0].student_id;
        }
    }

    async function loadStudentsView() {
        const params = new URLSearchParams({
            page: String(state.studentsPage),
            per_page: String(state.studentsPerPage),
            search: (document.getElementById("students-search")?.value || "").trim(),
            branch: document.getElementById("students-filter-branch")?.value || "",
            cohort_year: document.getElementById("students-filter-cohort")?.value || "",
            status: document.getElementById("students-filter-status")?.value || "",
            has_backlogs: document.getElementById("students-filter-backlogs")?.value || "",
        });

        try {
            const res = await apiRequest(`/admin/students?${params.toString()}`, { method: "GET" });
            const students = res.students || [];
            const pagination = res.pagination || {};
            const filters = res.filters || {};

            // Sync dropdown filter options dynamically from DB
            syncSelectOptions("students-filter-branch", filters.branches || [], "All Branches");
            syncSelectOptions("students-filter-cohort", filters.cohort_years || [], "All Cohorts");

            document.getElementById("students-total-count").textContent = String(pagination.total ?? students.length);
            document.getElementById("students-page-info").textContent =
                `Page ${pagination.page || 1} of ${pagination.total_pages || 1} (${pagination.total || 0} total)`;
            document.getElementById("students-prev-page").disabled = (pagination.page || 1) <= 1;
            document.getElementById("students-next-page").disabled =
                (pagination.page || 1) >= (pagination.total_pages || 1);

            const tbody = document.getElementById("students-table-body");
            if (!students.length) {
                tbody.innerHTML = '<tr><td colspan="8" class="admin-empty-state"><i class="fa-solid fa-user-slash"></i>No matching students found.</td></tr>';
                return;
            }

            tbody.innerHTML = students
                .map((s) => {
                    const cgpaText = s.latest_cgpa !== null ? Number(s.latest_cgpa).toFixed(2) : "--";
                    const probText = s.placement_probability !== null ? `${s.placement_probability}%` : "--";
                    const statusBadge = s.is_active
                        ? '<span class="badge badge-success"><span class="badge-dot"></span>Active</span>'
                        : '<span class="badge badge-danger"><span class="badge-dot"></span>Inactive</span>';
                    const backlogBadge =
                        s.active_backlogs > 0
                            ? `<span class="badge badge-warning">${s.active_backlogs} backlog(s)</span>`
                            : '<span style="color:#64748B;font-size:0.75rem;">0 backlogs</span>';

                    return `
                    <tr>
                        <td><span style="font-family:var(--font-mono);color:#64748B;">#${s.student_id}</span></td>
                        <td>
                            <div class="student-cell" style="cursor:pointer;" onclick="openStudentDrawer(${s.student_id})">
                                <div class="student-avatar-sm">${escapeHtml(getInitials(s.full_name))}</div>
                                <div>
                                    <div class="student-cell-name">${escapeHtml(s.full_name)}</div>
                                    <div class="student-cell-sub">${escapeHtml(s.email)}</div>
                                </div>
                            </div>
                        </td>
                        <td>
                            <div style="font-weight:600;">${escapeHtml(s.academic_branch || "Unassigned")}</div>
                            <div class="student-cell-sub">Cohort ${escapeHtml(s.cohort_year || "--")}</div>
                        </td>
                        <td>
                            <div style="font-family:var(--font-mono);font-weight:700;color:#0F172A;">CGPA: ${cgpaText}</div>
                            <div>${backlogBadge}</div>
                        </td>
                        <td>
                            <span class="badge ${tierBadgeClass(s.readiness_tier)}">${escapeHtml(probText)} &bull; ${escapeHtml(s.readiness_tier)}</span>
                            <div class="student-cell-sub" style="margin-top:3px;">${escapeHtml(s.top_career || "No career prediction yet")}</div>
                        </td>
                        <td>${escapeHtml(formatDate(s.created_at))}</td>
                        <td>${statusBadge}</td>
                        <td>
                            <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
                                <button type="button" class="btn btn-outline btn-small" title="Open Profile" onclick="openStudentDrawer(${s.student_id})">
                                    <i class="fa-regular fa-eye"></i>
                                </button>
                                <button type="button" class="btn btn-outline btn-small" title="Edit Student" onclick="openEditStudentModal(${s.student_id})">
                                    <i class="fa-solid fa-pen"></i>
                                </button>
                                <button type="button" class="btn btn-outline btn-small btn-danger-outline" title="Delete Student" onclick="confirmDeleteStudent(${s.student_id}, '${escapeHtml(s.full_name).replace(/'/g, "\\'")}')">
                                    <i class="fa-solid fa-trash"></i>
                                </button>
                            </div>
                        </td>
                    </tr>`;
                })
                .join("");
        } catch (err) {
            showToast(`Failed to load students: ${err.message}`, "error");
        }
    }

    function syncSelectOptions(selectId, values, defaultLabel) {
        const sel = document.getElementById(selectId);
        if (!sel) return;
        const current = sel.value;
        sel.innerHTML =
            `<option value="">${escapeHtml(defaultLabel)}</option>` +
            values.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("");
        if (current && values.map(String).includes(String(current))) {
            sel.value = current;
        }
    }

    // ── Individual Student Profile Drawer ─────────────────────────────────────
    async function openStudentDrawer(studentId) {
        state.drawerStudentId = studentId;
        const overlay = document.getElementById("student-profile-drawer");
        const content = document.getElementById("drawer-body-content");
        overlay.classList.add("show");
        overlay.setAttribute("aria-hidden", "false");
        content.innerHTML = '<div class="admin-empty-state">Loading student profile from database...</div>';

        try {
            const detail = await apiRequest(`/admin/students/${studentId}`, { method: "GET" });
            renderStudentDrawer(detail);
        } catch (err) {
            content.innerHTML = `<div class="admin-empty-state" style="color:#DC2626;">Error loading student: ${escapeHtml(err.message)}</div>`;
        }
    }
    window.openStudentDrawer = openStudentDrawer;

    function closeStudentDrawer() {
        const overlay = document.getElementById("student-profile-drawer");
        overlay.classList.remove("show");
        overlay.setAttribute("aria-hidden", "true");
    }

    function renderStudentDrawer(detail) {
        const user = detail.user || {};
        const summary = detail.summary || {};
        const academics = detail.academics || [];
        const skills = detail.skills || {};
        const links = detail.platform_links || {};
        const predictions = detail.predictions || [];

        document.getElementById("drawer-student-avatar").textContent = getInitials(user.full_name);
        document.getElementById("drawer-student-name").textContent = user.full_name || "Student";
        document.getElementById("drawer-student-meta").textContent =
            `ID #${user.student_id} • ${user.email} • Registered ${formatDate(user.created_at)}`;

        const techTagsHtml = (skills.technical_skills || []).length
            ? skills.technical_skills.map((t) => `<span class="skill-tag-pill">${escapeHtml(t)}</span>`).join("")
            : '<span class="student-cell-sub">No technical skill tags saved</span>';

        const certsHtml = (skills.certifications || []).length
            ? skills.certifications
                  .map(
                      (c) => `
                  <div class="cert-card-item">
                      <div>
                          <strong>${escapeHtml(typeof c === "string" ? c : c.name || "Certification")}</strong>
                          <div class="student-cell-sub">${escapeHtml(c.issuer || "")} ${c.year ? "• " + escapeHtml(c.year) : ""}</div>
                      </div>
                      <span class="badge badge-success">Verified</span>
                  </div>`
                  )
                  .join("")
            : '<div class="student-cell-sub">No certifications saved yet.</div>';

        const acadRowsHtml = academics.length
            ? academics
                  .map(
                      (a) => `
                  <tr>
                      <td><strong>Sem ${a.semester}</strong></td>
                      <td style="font-family:var(--font-mono);font-weight:700;color:#16A34A;">${Number(a.cgpa).toFixed(2)}</td>
                      <td>${a.sgpa !== null && a.sgpa !== undefined ? Number(a.sgpa).toFixed(2) : "--"}</td>
                      <td>${a.marks_pct !== null && a.marks_pct !== undefined ? a.marks_pct + "%" : "--"}</td>
                      <td>${a.attendance_pct ?? 0}%</td>
                      <td>${a.active_backlogs ?? 0}</td>
                      <td>${escapeHtml(a.remarks || "--")}</td>
                  </tr>`
                  )
                  .join("")
            : '<tr><td colspan="7" class="admin-empty-state">No academic semester records saved yet.</td></tr>';

        const predictionsHtml = predictions.length
            ? predictions.map((p) => renderPredictionCardHtml(p, false)).join("")
            : '<div class="admin-empty-state">No career prediction records yet. Click "Run Assessment" above to generate and save one.</div>';

        document.getElementById("drawer-body-content").innerHTML = `
            <div class="kpi-ribbon-grid" style="grid-template-columns: repeat(4, 1fr); margin-bottom: 1.25rem;">
                <div class="kpi-card" style="padding:0.9rem;">
                    <div class="kpi-data">
                        <span class="kpi-label">Latest CGPA</span>
                        <span class="kpi-value" style="font-size:1.3rem;">${summary.latest_cgpa !== null ? Number(summary.latest_cgpa).toFixed(2) : "--"}</span>
                    </div>
                </div>
                <div class="kpi-card" style="padding:0.9rem;">
                    <div class="kpi-data">
                        <span class="kpi-label">Placement Odds</span>
                        <span class="kpi-value" style="font-size:1.3rem;">${summary.placement_probability !== null ? summary.placement_probability + "%" : "--"}</span>
                    </div>
                </div>
                <div class="kpi-card" style="padding:0.9rem;">
                    <div class="kpi-data">
                        <span class="kpi-label">LeetCode Solved</span>
                        <span class="kpi-value" style="font-size:1.3rem;">${skills.problems_solved ?? 0}</span>
                    </div>
                </div>
                <div class="kpi-card" style="padding:0.9rem;">
                    <div class="kpi-data">
                        <span class="kpi-label">GitHub Commits</span>
                        <span class="kpi-value" style="font-size:1.3rem;">${skills.total_commits ?? 0}</span>
                    </div>
                </div>
            </div>

            <div class="dash-card" style="margin-bottom: 1.25rem;">
                <div class="dash-card-header">
                    <div class="dash-card-title-group">
                        <div class="dash-card-icon"><i class="fa-regular fa-id-card"></i></div>
                        <h2>Student Information &amp; Platforms</h2>
                    </div>
                    <span class="badge ${user.is_active ? "badge-success" : "badge-danger"}">${user.is_active ? "Active" : "Inactive"}</span>
                </div>
                <div class="dash-card-body">
                    <div class="form-row-3" style="margin-bottom:0.85rem;">
                        <div><span class="kpi-label">Branch</span><div style="font-weight:600;">${escapeHtml(user.academic_branch || "Unassigned")}</div></div>
                        <div><span class="kpi-label">Cohort Year</span><div style="font-weight:600;">${escapeHtml(user.cohort_year || "--")}</div></div>
                        <div><span class="kpi-label">Last Login</span><div style="font-weight:600;">${escapeHtml(formatDateTime(user.last_login_at))}</div></div>
                    </div>
                    <div class="form-row-3">
                        <div><span class="kpi-label">GitHub</span><div style="font-family:var(--font-mono);font-size:0.82rem;">${escapeHtml(links.github_username || "Not linked")}</div></div>
                        <div><span class="kpi-label">LeetCode</span><div style="font-family:var(--font-mono);font-size:0.82rem;">${escapeHtml(links.leetcode_username || "Not linked")}</div></div>
                        <div><span class="kpi-label">Contest Rating</span><div style="font-family:var(--font-mono);font-weight:700;">${skills.contest_rating ?? 0}</div></div>
                    </div>
                </div>
            </div>

            <div class="dash-card" style="margin-bottom: 1.25rem;">
                <div class="dash-card-header">
                    <div class="dash-card-title-group">
                        <div class="dash-card-icon"><i class="fa-solid fa-graduation-cap"></i></div>
                        <h2>Saved Academic History</h2>
                    </div>
                </div>
                <div class="dash-card-body" style="padding:0;">
                    <div class="admin-table-wrap">
                        <table class="admin-table">
                            <thead><tr><th>Sem</th><th>CGPA</th><th>SGPA</th><th>Marks %</th><th>Attendance</th><th>Backlogs</th><th>Remarks</th></tr></thead>
                            <tbody>${acadRowsHtml}</tbody>
                        </table>
                    </div>
                </div>
            </div>

            <div class="dash-card" style="margin-bottom: 1.25rem;">
                <div class="dash-card-header">
                    <div class="dash-card-title-group">
                        <div class="dash-card-icon"><i class="fa-solid fa-code"></i></div>
                        <h2>Technical Skills &amp; Certifications</h2>
                    </div>
                </div>
                <div class="dash-card-body">
                    <div class="form-row-3" style="margin-bottom: 0.9rem;">
                        <div><span class="kpi-label">DSA</span><div style="font-weight:700;">${skills.dsa_score ?? 0}%</div></div>
                        <div><span class="kpi-label">Python</span><div style="font-weight:700;">${skills.python_prof ?? 0}%</div></div>
                        <div><span class="kpi-label">C++</span><div style="font-weight:700;">${skills.cpp_prof ?? 0}%</div></div>
                        <div><span class="kpi-label">AI / ML</span><div style="font-weight:700;">${skills.aiml_knowledge ?? 0}%</div></div>
                        <div><span class="kpi-label">Communication</span><div style="font-weight:700;">${skills.communication_score ?? 0}%</div></div>
                        <div><span class="kpi-label">Projects / Internships</span><div style="font-weight:700;">${skills.project_count ?? 0} proj &bull; ${skills.internship_exp ?? 0} mo</div></div>
                    </div>
                    <div style="margin-bottom: 0.9rem;">
                        <span class="kpi-label" style="display:block;margin-bottom:0.4rem;">Technical Skill Tags</span>
                        <div class="tag-list">${techTagsHtml}</div>
                    </div>
                    <div>
                        <span class="kpi-label" style="display:block;margin-bottom:0.4rem;">Certifications (${skills.certifications_count ?? 0})</span>
                        <div style="display:flex;flex-direction:column;gap:0.4rem;">${certsHtml}</div>
                    </div>
                </div>
            </div>

            <div>
                <h3 style="margin-bottom:0.75rem;"><i class="fa-solid fa-compass" style="color:#16A34A;margin-right:6px;"></i>Career Prediction History (${predictions.length})</h3>
                ${predictionsHtml}
            </div>
        `;
    }

    // ── Create / Edit / Delete Student Modal ──────────────────────────────────
    function openCreateStudentModal() {
        document.getElementById("student-modal-title").textContent = "Register New Student";
        document.getElementById("modal-student-id").value = "";
        document.getElementById("modal-student-name").value = "";
        document.getElementById("modal-student-email").value = "";
        document.getElementById("modal-student-password").value = "";
        document.getElementById("modal-student-password").required = true;
        document.getElementById("modal-password-group").style.display = "block";
        document.getElementById("modal-student-branch").value = "Computer Science & Engineering";
        document.getElementById("modal-student-cohort").value = "2026";
        document.getElementById("modal-active-group").style.display = "none";
        document.getElementById("student-modal").classList.add("show");
    }

    async function openEditStudentModal(studentId) {
        try {
            const detail = await apiRequest(`/admin/students/${studentId}`, { method: "GET" });
            const u = detail.user || {};
            document.getElementById("student-modal-title").textContent = `Edit Student #${studentId}`;
            document.getElementById("modal-student-id").value = String(studentId);
            document.getElementById("modal-student-name").value = u.full_name || "";
            document.getElementById("modal-student-email").value = u.email || "";
            document.getElementById("modal-student-password").required = false;
            document.getElementById("modal-password-group").style.display = "none";
            document.getElementById("modal-student-branch").value = u.academic_branch || "";
            document.getElementById("modal-student-cohort").value = u.cohort_year || "";
            document.getElementById("modal-active-group").style.display = "block";
            document.getElementById("modal-student-active").checked = Boolean(u.is_active);
            document.getElementById("student-modal").classList.add("show");
        } catch (err) {
            showToast(`Failed to load student: ${err.message}`, "error");
        }
    }
    window.openEditStudentModal = openEditStudentModal;

    function closeStudentModal() {
        document.getElementById("student-modal").classList.remove("show");
    }
    window.closeStudentModal = closeStudentModal;

    function downloadCsv(filename, headers, rows) {
        const escapeCsv = (val) => {
            const s = val === null || val === undefined ? "" : String(val);
            return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
        };
        const lines = [headers.map(escapeCsv).join(",")];
        rows.forEach((row) => lines.push(row.map(escapeCsv).join(",")));
        const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
    }

    window.confirmDeleteStudent = async function (studentId, fullName) {
        if (!window.confirm(`Delete student "${fullName}" (#${studentId}) and all linked academic/prediction records?`)) {
            return;
        }
        try {
            await apiRequest(`/admin/students/${studentId}`, { method: "DELETE" });
            showToast(`Deleted student ${fullName}`);
            await refreshStudentDropdownCache();
            if (state.activeView === "students") loadStudentsView();
            else if (state.activeView === "dashboard") loadOverviewView();
        } catch (err) {
            showToast(`Delete failed: ${err.message}`, "error");
        }
    };

    // ── VIEW 3: Academics, Skills & Predictions ───────────────────────────────
    async function loadAcademicsView() {
        await refreshStudentDropdownCache();
        if (state.selectedAcadStudentId) {
            await loadSelectedStudentForAcademics(state.selectedAcadStudentId);
        }
        await loadAllAcademicLedger();
        if (state.activeAcadSubtab === "predictions") {
            await loadPredictionsRecords();
        }
    }

    async function loadSelectedStudentForAcademics(studentId) {
        if (!studentId) return;
        state.selectedAcadStudentId = Number(studentId);
        try {
            const detail = await apiRequest(`/admin/students/${studentId}`, { method: "GET" });
            state.selectedAcadDetail = detail;
            populateAcademicEditorFromDetail(detail);
            populateSkillsEditorFromDetail(detail);
            if (state.activeAcadSubtab === "predictions") {
                loadPredictionsRecords();
            }
        } catch (err) {
            showToast(`Could not load student data: ${err.message}`, "error");
        }
    }

    function populateAcademicEditorFromDetail(detail) {
        const user = detail.user || {};
        const academics = detail.academics || [];
        document.getElementById("acad-history-student-label").textContent = `${user.full_name} (#${user.student_id})`;

        const tbody = document.getElementById("acad-student-history-body");
        if (!academics.length) {
            tbody.innerHTML = '<tr><td colspan="6" class="admin-empty-state">No semester records saved yet. Use the form on the left to add one.</td></tr>';
            state.editingSubjects = [];
            renderSubjectsBuilder();
            return;
        }

        tbody.innerHTML = academics
            .map(
                (a) => `
            <tr>
                <td><strong>Sem ${a.semester}</strong></td>
                <td style="font-family:var(--font-mono);font-weight:700;color:#16A34A;">
                    ${Number(a.cgpa).toFixed(2)} ${a.sgpa !== null && a.sgpa !== undefined ? `<span style="color:#64748B;font-weight:500;">/ ${Number(a.sgpa).toFixed(2)}</span>` : ""}
                </td>
                <td>${a.marks_pct !== null && a.marks_pct !== undefined ? a.marks_pct + "%" : "--"}</td>
                <td>${a.attendance_pct ?? 0}%</td>
                <td>${a.active_backlogs ?? 0}</td>
                <td>
                    <div style="display:flex;gap:0.35rem;">
                        <button type="button" class="btn btn-outline btn-small" onclick="loadAcademicRowIntoForm(${a.semester})">Edit</button>
                        <button type="button" class="btn btn-outline btn-small btn-danger-outline" onclick="deleteAcademicRow(${user.student_id}, ${a.record_id})">
                            <i class="fa-solid fa-trash"></i>
                        </button>
                    </div>
                </td>
            </tr>`
            )
            .join("");

        // Pre-fill latest semester into form
        const latest = academics[academics.length - 1];
        loadAcademicRecordValues(latest);
    }

    function loadAcademicRecordValues(rec) {
        if (!rec) return;
        document.getElementById("acad-semester").value = rec.semester ?? 6;
        document.getElementById("acad-cgpa").value = rec.cgpa ?? "";
        document.getElementById("acad-sgpa").value = rec.sgpa ?? "";
        document.getElementById("acad-marks-pct").value = rec.marks_pct ?? "";
        document.getElementById("acad-attendance").value = rec.attendance_pct ?? 85;
        document.getElementById("acad-backlogs").value = rec.active_backlogs ?? 0;
        document.getElementById("acad-tenth").value = rec.tenth_pct ?? "";
        document.getElementById("acad-twelfth").value = rec.twelfth_pct ?? "";
        document.getElementById("acad-credits").value = rec.credits_completed ?? "";
        document.getElementById("acad-remarks").value = rec.remarks ?? "";
        state.editingSubjects = Array.isArray(rec.subjects) ? rec.subjects.map((s) => ({ ...s })) : [];
        renderSubjectsBuilder();
    }

    window.loadAcademicRowIntoForm = function (semester) {
        const academics = state.selectedAcadDetail?.academics || [];
        const match = academics.find((a) => Number(a.semester) === Number(semester));
        if (match) loadAcademicRecordValues(match);
    };

    window.deleteAcademicRow = async function (studentId, recordId) {
        if (!window.confirm("Delete this semester academic record?")) return;
        try {
            const res = await apiRequest(`/admin/students/${studentId}/academics/${recordId}`, { method: "DELETE" });
            showToast("Academic record deleted");
            state.selectedAcadDetail = res.student;
            populateAcademicEditorFromDetail(res.student);
            loadAllAcademicLedger();
        } catch (err) {
            showToast(`Failed to delete record: ${err.message}`, "error");
        }
    };

    function renderSubjectsBuilder() {
        const container = document.getElementById("acad-subjects-container");
        if (!container) return;
        if (!state.editingSubjects.length) {
            container.innerHTML = '<div class="student-cell-sub">No subject-wise marks added for this semester yet.</div>';
            return;
        }
        container.innerHTML = state.editingSubjects
            .map(
                (subj, idx) => `
            <div class="subject-row">
                <input type="text" class="form-control subj-name" data-idx="${idx}" value="${escapeHtml(subj.subject || "")}" placeholder="Subject Name">
                <input type="number" step="0.1" class="form-control subj-marks" data-idx="${idx}" value="${escapeHtml(subj.marks ?? "")}" placeholder="Marks">
                <input type="number" step="0.1" class="form-control subj-max" data-idx="${idx}" value="${escapeHtml(subj.max_marks ?? 100)}" placeholder="Max">
                <input type="text" class="form-control subj-grade" data-idx="${idx}" value="${escapeHtml(subj.grade || "")}" placeholder="Grade">
                <button type="button" class="btn btn-outline btn-small btn-danger-outline" onclick="removeSubjectRow(${idx})"><i class="fa-solid fa-xmark"></i></button>
            </div>`
            )
            .join("");

        container.querySelectorAll("input").forEach((inp) => {
            inp.addEventListener("input", () => {
                const idx = Number(inp.getAttribute("data-idx"));
                if (!state.editingSubjects[idx]) return;
                if (inp.classList.contains("subj-name")) state.editingSubjects[idx].subject = inp.value;
                else if (inp.classList.contains("subj-marks")) state.editingSubjects[idx].marks = inp.value === "" ? null : Number(inp.value);
                else if (inp.classList.contains("subj-max")) state.editingSubjects[idx].max_marks = inp.value === "" ? 100 : Number(inp.value);
                else if (inp.classList.contains("subj-grade")) state.editingSubjects[idx].grade = inp.value;
            });
        });
    }

    window.removeSubjectRow = function (idx) {
        state.editingSubjects.splice(idx, 1);
        renderSubjectsBuilder();
    };

    async function loadAllAcademicLedger() {
        const search = (document.getElementById("acad-all-search")?.value || "").trim();
        try {
            const res = await apiRequest(`/admin/academics?search=${encodeURIComponent(search)}`, { method: "GET" });
            const records = res.records || [];
            const tbody = document.getElementById("acad-all-ledger-body");
            if (!records.length) {
                tbody.innerHTML = '<tr><td colspan="9" class="admin-empty-state">No academic records found.</td></tr>';
                return;
            }
            tbody.innerHTML = records
                .map(
                    (r) => `
                <tr style="cursor:pointer;" onclick="openAcademicsTab('marks', ${r.student_id})">
                    <td>
                        <div class="student-cell-name">${escapeHtml(r.student_name)}</div>
                        <div class="student-cell-sub">${escapeHtml(r.student_email)}</div>
                    </td>
                    <td>${escapeHtml(r.academic_branch || "--")}</td>
                    <td><strong>Sem ${r.semester}</strong></td>
                    <td style="font-family:var(--font-mono);font-weight:700;color:#16A34A;">${Number(r.cgpa).toFixed(2)}</td>
                    <td>${r.sgpa !== null && r.sgpa !== undefined ? Number(r.sgpa).toFixed(2) : "--"}</td>
                    <td>${r.marks_pct !== null && r.marks_pct !== undefined ? r.marks_pct + "%" : "--"}</td>
                    <td>${r.tenth_pct ?? "--"} / ${r.twelfth_pct ?? "--"}</td>
                    <td>${r.attendance_pct ?? 0}%</td>
                    <td>${r.active_backlogs ?? 0}</td>
                </tr>`
                )
                .join("");
        } catch (err) {
            showToast(`Failed to load academic ledger: ${err.message}`, "error");
        }
    }

    // ── Sub-pane 3B: Skills, Certifications & GitHub/LeetCode ─────────────────
    function populateSkillsEditorFromDetail(detail) {
        const sk = detail.skills || {};
        const links = detail.platform_links || {};

        document.getElementById("sk-dsa").value = sk.dsa_score ?? 0;
        document.getElementById("sk-python").value = sk.python_prof ?? 0;
        document.getElementById("sk-cpp").value = sk.cpp_prof ?? 0;
        document.getElementById("sk-aiml").value = sk.aiml_knowledge ?? 0;
        document.getElementById("sk-comm").value = sk.communication_score ?? 0;
        document.getElementById("sk-projects").value = sk.project_count ?? 0;
        document.getElementById("sk-internship").value = sk.internship_exp ?? 0;

        document.getElementById("sk-github-handle").value = links.github_username || "";
        document.getElementById("sk-leetcode-handle").value = links.leetcode_username || "";
        document.getElementById("sk-commits").value = sk.total_commits ?? 0;
        document.getElementById("sk-repos").value = sk.github_repos ?? 0;
        document.getElementById("sk-rating").value = sk.contest_rating ?? 0;
        document.getElementById("sk-solved").value = sk.problems_solved ?? 0;
        document.getElementById("sk-lc-easy").value = sk.leetcode_easy ?? 0;
        document.getElementById("sk-lc-medium").value = sk.leetcode_medium ?? 0;
        document.getElementById("sk-lc-hard").value = sk.leetcode_hard ?? 0;

        state.editingSkillTags = Array.isArray(sk.technical_skills) ? [...sk.technical_skills] : [];
        state.editingCertifications = Array.isArray(sk.certifications) ? sk.certifications.map((c) => (typeof c === "string" ? { name: c, issuer: "", year: "" } : { ...c })) : [];
        renderSkillTagsList();
        renderCertsList();
    }

    function renderSkillTagsList() {
        const container = document.getElementById("sk-tags-list");
        if (!container) return;
        if (!state.editingSkillTags.length) {
            container.innerHTML = '<span class="student-cell-sub">No technical skills added yet.</span>';
            return;
        }
        container.innerHTML = state.editingSkillTags
            .map(
                (tag, i) => `
            <span class="skill-tag-pill">
                ${escapeHtml(tag)}
                <button type="button" onclick="removeSkillTag(${i})" aria-label="Remove">&times;</button>
            </span>`
            )
            .join("");
    }
    window.removeSkillTag = function (idx) {
        state.editingSkillTags.splice(idx, 1);
        renderSkillTagsList();
    };

    function renderCertsList() {
        const container = document.getElementById("sk-certs-list");
        if (!container) return;
        if (!state.editingCertifications.length) {
            container.innerHTML = '<span class="student-cell-sub">No certifications saved yet.</span>';
            return;
        }
        container.innerHTML = state.editingCertifications
            .map(
                (c, i) => `
            <div class="cert-card-item">
                <div>
                    <strong>${escapeHtml(c.name || "Certification")}</strong>
                    <div class="student-cell-sub">${escapeHtml(c.issuer || "Verified")} ${c.year ? "• " + escapeHtml(c.year) : ""}</div>
                </div>
                <button type="button" class="btn btn-outline btn-small btn-danger-outline" onclick="removeCertItem(${i})">
                    <i class="fa-solid fa-trash"></i>
                </button>
            </div>`
            )
            .join("");
    }
    window.removeCertItem = function (idx) {
        state.editingCertifications.splice(idx, 1);
        renderCertsList();
    };

    // ── Sub-pane 3C: Career Prediction Records ────────────────────────────────
    async function loadPredictionsRecords() {
        const search = (document.getElementById("pred-search")?.value || "").trim();
        const tier = document.getElementById("pred-filter-tier")?.value || "";
        const selectedOnly = document.getElementById("pred-filter-selected-student")?.checked;
        const params = new URLSearchParams({ search, readiness_tier: tier, per_page: "50" });
        if (selectedOnly && state.selectedAcadStudentId) {
            params.set("student_id", String(state.selectedAcadStudentId));
        }

        const container = document.getElementById("predictions-records-container");
        if (!container) return;

        try {
            const res = await apiRequest(`/admin/predictions?${params.toString()}`, { method: "GET" });
            const list = res.predictions || [];
            if (!list.length) {
                container.innerHTML = '<div class="dash-card"><div class="admin-empty-state"><i class="fa-solid fa-compass"></i>No career prediction records match the current filters.</div></div>';
                return;
            }
            container.innerHTML = list.map((p) => renderPredictionCardHtml(p, true)).join("");
        } catch (err) {
            container.innerHTML = `<div class="admin-empty-state" style="color:#DC2626;">Error loading predictions: ${escapeHtml(err.message)}</div>`;
        }
    }

    function renderPredictionCardHtml(p, includeStudentHeader = true) {
        const prob =
            p.placement_probability !== null && p.placement_probability !== undefined
                ? `${Math.round(Number(p.placement_probability) * 100)}%`
                : "N/A";
        const roles = Array.isArray(p.career_matches) ? p.career_matches : [];
        const gaps = Array.isArray(p.skill_gaps) ? p.skill_gaps : [];
        const suggestions = Array.isArray(p.improvement_suggestions) ? p.improvement_suggestions : [];

        const rolesHtml = roles.length
            ? roles
                  .slice(0, 4)
                  .map(
                      (r) => `
                  <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.8rem;margin-bottom:0.35rem;">
                      <span><strong>${escapeHtml(r.career)}</strong></span>
                      <span class="badge badge-success">${Math.round(Number(r.match_pct || 0))}%</span>
                  </div>`
                  )
                  .join("")
            : p.target_career_path
            ? `<div style="font-size:0.82rem;"><strong>${escapeHtml(p.target_career_path)}</strong></div>`
            : '<div class="student-cell-sub">No role matches recorded</div>';

        const gapsHtml = gaps.length
            ? gaps
                  .slice(0, 5)
                  .map(
                      (g) => `
                  <div style="display:flex;justify-content:space-between;font-size:0.78rem;margin-bottom:0.3rem;">
                      <span>${escapeHtml(String(g.skill || "").replace(/_/g, " "))}</span>
                      <span style="font-family:var(--font-mono);color:#DC2626;font-weight:600;">-${g.gap} (${g.current}/${g.required})</span>
                  </div>`
                  )
                  .join("")
            : '<div class="student-cell-sub">No significant skill gaps identified</div>';

        const sugHtml = suggestions.length
            ? `<ul style="padding-left:1.1rem;margin:0;font-size:0.78rem;color:#334155;">${suggestions
                  .slice(0, 4)
                  .map((s) => `<li style="margin-bottom:0.25rem;">${escapeHtml(s)}</li>`)
                  .join("")}</ul>`
            : '<div class="student-cell-sub">No improvement notes recorded</div>';

        return `
        <div class="prediction-record-card">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:wrap;">
                <div>
                    ${
                        includeStudentHeader
                            ? `<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.2rem;">
                                   <strong style="font-size:0.98rem;cursor:pointer;color:#0F172A;" onclick="openStudentDrawer(${p.student_id})">${escapeHtml(p.student_name || "Student #" + p.student_id)}</strong>
                                   <span class="student-cell-sub">${escapeHtml(p.student_email || "")}</span>
                               </div>`
                            : ""
                    }
                    <div class="student-cell-sub">
                        Prediction #${p.prediction_id} &bull; ${escapeHtml(formatDateTime(p.created_at))}
                        ${p.target_career_path ? ` &bull; Target: <strong>${escapeHtml(p.target_career_path)}</strong>` : ""}
                    </div>
                </div>
                <div style="display:flex;align-items:center;gap:0.5rem;">
                    <span class="badge ${tierBadgeClass(p.readiness_tier)}">Readiness: ${escapeHtml(prob)} ${p.readiness_tier ? "— " + escapeHtml(p.readiness_tier) : ""}</span>
                    <button type="button" class="btn btn-outline btn-small btn-danger-outline" title="Delete Prediction" onclick="deletePredictionRecord(${p.prediction_id})">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                </div>
            </div>

            <div class="prediction-split-grid">
                <div class="prediction-subbox">
                    <h4><i class="fa-solid fa-briefcase" style="color:#16A34A;margin-right:4px;"></i> Recommended Job Roles</h4>
                    ${rolesHtml}
                </div>
                <div class="prediction-subbox">
                    <h4><i class="fa-solid fa-sliders" style="color:#F59E0B;margin-right:4px;"></i> Skill Gaps</h4>
                    ${gapsHtml}
                </div>
                <div class="prediction-subbox">
                    <h4><i class="fa-solid fa-lightbulb" style="color:#0284C7;margin-right:4px;"></i> Improvement Suggestions</h4>
                    ${sugHtml}
                </div>
            </div>
        </div>`;
    }

    window.deletePredictionRecord = async function (predictionId) {
        if (!window.confirm(`Delete prediction record #${predictionId}?`)) return;
        try {
            await apiRequest(`/admin/predictions/${predictionId}`, { method: "DELETE" });
            showToast("Prediction record deleted");
            if (state.drawerStudentId) {
                const detail = await apiRequest(`/admin/students/${state.drawerStudentId}`, { method: "GET" });
                renderStudentDrawer(detail);
            }
            if (state.activeView === "academics" && state.activeAcadSubtab === "predictions") {
                loadPredictionsRecords();
            }
            if (state.activeView === "dashboard") {
                loadOverviewView();
            }
        } catch (err) {
            showToast(`Delete failed: ${err.message}`, "error");
        }
    };

    async function triggerStudentAssessment(studentId) {
        if (!studentId) {
            showToast("Please select a student first.", "error");
            return;
        }
        try {
            showToast("Running ML assessment & saving to database...");
            await apiRequest(`/admin/students/${studentId}/predictions/run`, {
                method: "POST",
                body: {},
            });
            showToast("Career prediction, skill gaps & suggestions saved!");
            if (state.drawerStudentId === Number(studentId)) {
                const detail = await apiRequest(`/admin/students/${studentId}`, { method: "GET" });
                renderStudentDrawer(detail);
            }
            if (state.activeView === "academics" && state.activeAcadSubtab === "predictions") {
                loadPredictionsRecords();
            }
            if (state.activeView === "dashboard") loadOverviewView();
            if (state.activeView === "students") loadStudentsView();
        } catch (err) {
            showToast(`Assessment error: ${err.message}`, "error");
        }
    }

    // ── VIEW 4: Student Analytics ─────────────────────────────────────────────
    async function loadAnalyticsView() {
        const branch = document.getElementById("analytics-filter-branch")?.value || "";
        const cohort = document.getElementById("analytics-filter-cohort")?.value || "";
        const params = new URLSearchParams({ branch, cohort_year: cohort });

        try {
            const data = await apiRequest(`/admin/analytics?${params.toString()}`, { method: "GET" });
            const filters = data.filters || {};
            syncSelectOptions("analytics-filter-branch", filters.branches || [], "All Branches");
            syncSelectOptions("analytics-filter-cohort", filters.cohort_years || [], "All Cohorts");

            renderAnalyticsCharts(data);
            renderAnalyticsTables(data.progress_analytics || {});
        } catch (err) {
            showToast(`Failed to load analytics: ${err.message}`, "error");
        }
    }

    function renderAnalyticsCharts(data) {
        if (typeof Chart === "undefined") return;

        // 1. CGPA Performance across Semesters
        const cgpaSemCtx = document.getElementById("analyticsCgpaSemChart");
        if (cgpaSemCtx) {
            destroyChart("analyticsCgpaSem");
            const rows = data.cgpa_by_semester || [];
            state.charts.analyticsCgpaSem = new Chart(cgpaSemCtx, {
                type: "line",
                data: {
                    labels: rows.map((r) => r.semester),
                    datasets: [
                        {
                            label: "Average CGPA",
                            data: rows.map((r) => r.avg_cgpa),
                            borderColor: "#16A34A",
                            backgroundColor: "rgba(34, 197, 94, 0.14)",
                            fill: true,
                            tension: 0.3,
                            borderWidth: 3,
                        },
                        {
                            label: "Max CGPA",
                            data: rows.map((r) => r.max_cgpa),
                            borderColor: "#0284C7",
                            borderDash: [5, 4],
                            fill: false,
                            tension: 0.3,
                        },
                        {
                            label: "Min CGPA",
                            data: rows.map((r) => r.min_cgpa),
                            borderColor: "#F59E0B",
                            borderDash: [3, 3],
                            fill: false,
                            tension: 0.3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { y: { min: 0, max: 10, grid: { color: "#F1F5F9" } }, x: { grid: { display: false } } },
                },
            });
        }

        // 2. Branch Comparison
        const branchCtx = document.getElementById("analyticsBranchChart");
        if (branchCtx) {
            destroyChart("analyticsBranch");
            const branches = data.branch_comparison || [];
            state.charts.analyticsBranch = new Chart(branchCtx, {
                type: "bar",
                data: {
                    labels: branches.map((b) => b.branch),
                    datasets: [
                        {
                            label: "Avg CGPA (x10 %)",
                            data: branches.map((b) => Math.round(b.avg_cgpa * 10)),
                            backgroundColor: "#22C55E",
                            borderRadius: 6,
                        },
                        {
                            label: "Avg Attendance (%)",
                            data: branches.map((b) => b.avg_attendance),
                            backgroundColor: "#86EFAC",
                            borderRadius: 6,
                        },
                        {
                            label: "Avg Readiness (%)",
                            data: branches.map((b) => b.avg_readiness),
                            backgroundColor: "#0284C7",
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { y: { beginAtZero: true, max: 100, grid: { color: "#F1F5F9" } }, x: { grid: { display: false } } },
                },
            });
        }

        // 3. Skills Radar
        const skillsCtx = document.getElementById("analyticsSkillsRadarChart");
        if (skillsCtx) {
            destroyChart("analyticsSkillsRadar");
            const prof = data.skills_distribution?.average_proficiency || {};
            state.charts.analyticsSkillsRadar = new Chart(skillsCtx, {
                type: "radar",
                data: {
                    labels: Object.keys(prof),
                    datasets: [
                        {
                            label: "Cohort Mean Score",
                            data: Object.values(prof),
                            borderColor: "#16A34A",
                            backgroundColor: "rgba(34, 197, 94, 0.2)",
                            pointBackgroundColor: "#16A34A",
                            borderWidth: 2,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { r: { min: 0, max: 100, ticks: { stepSize: 20 } } },
                },
            });
        }

        // 4. Tech Tags Frequency
        const tagsCtx = document.getElementById("analyticsTechTagsChart");
        if (tagsCtx) {
            destroyChart("analyticsTechTags");
            const tags = data.skills_distribution?.technical_tags || [];
            state.charts.analyticsTechTags = new Chart(tagsCtx, {
                type: "bar",
                data: {
                    labels: tags.length ? tags.map((t) => t.skill) : ["No tags yet"],
                    datasets: [
                        {
                            label: "Students",
                            data: tags.length ? tags.map((t) => t.count) : [0],
                            backgroundColor: "#16A34A",
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    indexAxis: "y",
                    plugins: { legend: { display: false } },
                    scales: { x: { beginAtZero: true, ticks: { stepSize: 1 } } },
                },
            });
        }
    }

    function renderAnalyticsTables(progress) {
        const topBody = document.getElementById("analytics-top-performers-body");
        const attBody = document.getElementById("analytics-attention-body");

        const top = progress.top_performers || [];
        topBody.innerHTML = top.length
            ? top
                  .map(
                      (s) => `
                  <tr style="cursor:pointer;" onclick="openStudentDrawer(${s.student_id})">
                      <td><strong>${escapeHtml(s.full_name)}</strong><div class="student-cell-sub">${escapeHtml(s.academic_branch || "")}</div></td>
                      <td style="font-family:var(--font-mono);font-weight:700;color:#16A34A;">${s.latest_cgpa !== null ? Number(s.latest_cgpa).toFixed(2) : "--"}</td>
                      <td><span class="badge ${tierBadgeClass(s.readiness_tier)}">${s.placement_probability !== null ? s.placement_probability + "%" : "--"}</span></td>
                      <td>${escapeHtml(s.top_career || "--")}</td>
                  </tr>`
                  )
                  .join("")
            : '<tr><td colspan="4" class="admin-empty-state">No student data available.</td></tr>';

        const need = progress.attention_needed || [];
        attBody.innerHTML = need.length
            ? need
                  .map(
                      (s) => `
                  <tr style="cursor:pointer;" onclick="openStudentDrawer(${s.student_id})">
                      <td><strong>${escapeHtml(s.full_name)}</strong><div class="student-cell-sub">${escapeHtml(s.academic_branch || "")}</div></td>
                      <td style="font-family:var(--font-mono);">${s.latest_cgpa !== null ? Number(s.latest_cgpa).toFixed(2) : "--"}</td>
                      <td><span class="badge badge-danger">${s.active_backlogs}</span></td>
                      <td><span class="badge ${tierBadgeClass(s.readiness_tier)}">${s.placement_probability !== null ? s.placement_probability + "%" : "Not Assessed"}</span></td>
                  </tr>`
                  )
                  .join("")
            : '<tr><td colspan="4" class="admin-empty-state">All students meet baseline thresholds!</td></tr>';
    }

    // ── VIEW 5: Settings ──────────────────────────────────────────────────────
    async function loadSettingsView() {
        try {
            const res = await apiRequest("/admin/settings", { method: "GET" });
            const settings = res.settings || {};
            document.getElementById("set-institution-name").value = settings.institution_name || "";
            document.getElementById("set-academic-year").value = settings.academic_year || "";
            document.getElementById("set-min-cgpa").value = settings.min_cgpa_eligibility || "6.5";
            document.getElementById("set-readiness-threshold").value = settings.placement_readiness_threshold || "70";
            document.getElementById("set-max-backlogs").value = settings.max_allowed_backlogs || "0";
            document.getElementById("set-auto-sync").checked = settings.auto_sync_platforms === "true";
            document.getElementById("set-allow-guest").checked = settings.allow_guest_mode === "true";

            const adminsList = document.getElementById("admin-accounts-list");
            const admins = res.admins || [];
            adminsList.innerHTML = admins
                .map(
                    (a) => `
                <div class="cert-card-item">
                    <div>
                        <strong>${escapeHtml(a.full_name)}</strong>
                        <div class="student-cell-sub">${escapeHtml(a.email)}</div>
                    </div>
                    <span class="badge badge-success">Admin</span>
                </div>`
                )
                .join("");
        } catch (err) {
            showToast(`Failed to load settings: ${err.message}`, "error");
        }
    }

    // ── Event Wiring ──────────────────────────────────────────────────────────
    function wireEventListeners() {
        // Admin Login Form
        const loginForm = document.getElementById("admin-login-form");
        if (loginForm) {
            loginForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const email = document.getElementById("admin-login-email").value.trim();
                const password = document.getElementById("admin-login-password").value;
                const errBox = document.getElementById("admin-login-error");
                const errText = document.getElementById("admin-login-error-text");
                const submitBtn = document.getElementById("admin-login-submit");

                errBox.style.display = "none";
                submitBtn.disabled = true;

                try {
                    const data = await apiRequest("/admin/auth/login", {
                        method: "POST",
                        body: { email, password },
                    });
                    if (data && data.access_token) {
                        setToken(data.access_token);
                        localStorage.setItem("dron_user_role", "admin");
                        localStorage.removeItem("dron_is_guest");
                        await verifyAdminSession();
                    }
                } catch (err) {
                    errText.textContent = err.message || "Authentication failed";
                    errBox.style.display = "flex";
                } finally {
                    submitBtn.disabled = false;
                }
            });
        }

        // Toggle login password visibility
        document.getElementById("admin-toggle-pw")?.addEventListener("click", () => {
            const pw = document.getElementById("admin-login-password");
            const icon = document.querySelector("#admin-toggle-pw i");
            if (!pw) return;
            const show = pw.type === "password";
            pw.type = show ? "text" : "password";
            if (icon) icon.className = show ? "fa-regular fa-eye-slash" : "fa-regular fa-eye";
        });

        // Logout
        document.getElementById("admin-logout-btn")?.addEventListener("click", () => {
            if (typeof clearToken === "function") clearToken();
            localStorage.removeItem("dron_user_role");
            showAuthGate();
        });

        // Sidebar nav
        document.querySelectorAll(".app-sidebar .nav-item[data-view]").forEach((btn) => {
            btn.addEventListener("click", () => switchAdminView(btn.getAttribute("data-view")));
        });
        document.getElementById("nav-quick-predictions")?.addEventListener("click", () => {
            window.openAcademicsTab("predictions");
        });

        // Mobile sidebar toggle
        document.getElementById("admin-mobile-toggle")?.addEventListener("click", () => {
            document.getElementById("admin-sidebar")?.classList.toggle("open");
        });

        // Topbar refresh & add student
        document.getElementById("btn-refresh-active-view")?.addEventListener("click", () => {
            switchAdminView(state.activeView);
            showToast("Refreshed live data from database");
        });
        document.getElementById("btn-topbar-add-student")?.addEventListener("click", openCreateStudentModal);
        document.getElementById("btn-students-add")?.addEventListener("click", openCreateStudentModal);

        // Students filters & pagination
        let searchTimer = null;
        document.getElementById("students-search")?.addEventListener("input", () => {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(() => {
                state.studentsPage = 1;
                loadStudentsView();
            }, 250);
        });
        ["students-filter-branch", "students-filter-cohort", "students-filter-status", "students-filter-backlogs"].forEach((id) => {
            document.getElementById(id)?.addEventListener("change", () => {
                state.studentsPage = 1;
                loadStudentsView();
            });
        });
        document.getElementById("students-export-csv")?.addEventListener("click", async () => {
            try {
                const params = new URLSearchParams({
                    page: "1",
                    per_page: "100",
                    search: (document.getElementById("students-search")?.value || "").trim(),
                    branch: document.getElementById("students-filter-branch")?.value || "",
                    cohort_year: document.getElementById("students-filter-cohort")?.value || "",
                    status: document.getElementById("students-filter-status")?.value || "",
                    has_backlogs: document.getElementById("students-filter-backlogs")?.value || "",
                });
                const res = await apiRequest(`/admin/students?${params.toString()}`, { method: "GET" });
                const list = res.students || [];
                if (!list.length) {
                    showToast("No students to export", "error");
                    return;
                }
                downloadCsv(
                    `dron_ai_students_${new Date().toISOString().slice(0, 10)}.csv`,
                    ["ID", "Full Name", "Email", "Branch", "Cohort", "CGPA", "Backlogs", "Placement %", "Readiness Tier", "Top Career", "Status"],
                    list.map((s) => [
                        s.student_id,
                        s.full_name,
                        s.email,
                        s.academic_branch || "",
                        s.cohort_year || "",
                        s.latest_cgpa ?? "",
                        s.active_backlogs ?? 0,
                        s.placement_probability ?? "",
                        s.readiness_tier || "",
                        s.top_career || "",
                        s.is_active ? "Active" : "Inactive",
                    ])
                );
                showToast(`Exported ${list.length} student(s) to CSV`);
            } catch (err) {
                showToast(`Export failed: ${err.message}`, "error");
            }
        });
        document.getElementById("students-reset-filters")?.addEventListener("click", () => {
            document.getElementById("students-search").value = "";
            document.getElementById("students-filter-branch").value = "";
            document.getElementById("students-filter-cohort").value = "";
            document.getElementById("students-filter-status").value = "";
            document.getElementById("students-filter-backlogs").value = "";
            state.studentsPage = 1;
            loadStudentsView();
        });
        document.getElementById("students-prev-page")?.addEventListener("click", () => {
            if (state.studentsPage > 1) {
                state.studentsPage--;
                loadStudentsView();
            }
        });
        document.getElementById("students-next-page")?.addEventListener("click", () => {
            state.studentsPage++;
            loadStudentsView();
        });

        // Student Create/Edit Modal submit
        document.getElementById("student-modal-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const studentId = document.getElementById("modal-student-id").value;
            const payload = {
                full_name: document.getElementById("modal-student-name").value.trim(),
                email: document.getElementById("modal-student-email").value.trim(),
                academic_branch: document.getElementById("modal-student-branch").value.trim() || null,
                cohort_year: document.getElementById("modal-student-cohort").value
                    ? Number(document.getElementById("modal-student-cohort").value)
                    : null,
            };

            try {
                if (studentId) {
                    payload.is_active = document.getElementById("modal-student-active").checked;
                    await apiRequest(`/admin/students/${studentId}`, { method: "PUT", body: payload });
                    showToast("Student profile updated");
                } else {
                    payload.password = document.getElementById("modal-student-password").value;
                    await apiRequest("/admin/students", { method: "POST", body: payload });
                    showToast("New student registered in database");
                }
                closeStudentModal();
                await refreshStudentDropdownCache();
                if (state.activeView === "students") loadStudentsView();
                else if (state.activeView === "dashboard") loadOverviewView();
            } catch (err) {
                showToast(`Save failed: ${err.message}`, "error");
            }
        });

        // Drawer buttons
        document.getElementById("drawer-close-btn")?.addEventListener("click", closeStudentDrawer);
        document.getElementById("student-profile-drawer")?.addEventListener("click", (e) => {
            if (e.target.id === "student-profile-drawer") closeStudentDrawer();
        });
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                closeStudentDrawer();
                closeStudentModal();
            }
        });
        document.getElementById("drawer-btn-run-prediction")?.addEventListener("click", () => {
            triggerStudentAssessment(state.drawerStudentId);
        });
        document.getElementById("drawer-btn-manage-academics")?.addEventListener("click", () => {
            const sid = state.drawerStudentId;
            closeStudentDrawer();
            window.openAcademicsTab("marks", sid);
        });

        // Academics sub-tabs & student selector
        document.querySelectorAll(".admin-subtab-btn[data-subtab]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const full = btn.getAttribute("data-subtab");
                const shortName = full.replace("academics-", "");
                switchAcademicsSubtab(shortName);
            });
        });
        document.getElementById("acad-student-select")?.addEventListener("change", (e) => {
            if (e.target.value) loadSelectedStudentForAcademics(Number(e.target.value));
        });
        document.getElementById("btn-acad-run-assessment")?.addEventListener("click", () => {
            triggerStudentAssessment(state.selectedAcadStudentId);
        });
        document.getElementById("btn-pred-run-now")?.addEventListener("click", () => {
            triggerStudentAssessment(state.selectedAcadStudentId);
        });

        // Subject rows add
        document.getElementById("btn-add-subject-row")?.addEventListener("click", () => {
            state.editingSubjects.push({ subject: "", marks: 0, max_marks: 100, grade: "" });
            renderSubjectsBuilder();
        });

        // Save Academic Record
        document.getElementById("acad-record-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            if (!state.selectedAcadStudentId) {
                showToast("Select a student first", "error");
                return;
            }
            const cleanOptFloat = (id) => {
                const v = document.getElementById(id).value;
                return v === "" ? null : Number(v);
            };
            const cleanOptInt = (id) => {
                const v = document.getElementById(id).value;
                return v === "" ? null : parseInt(v, 10);
            };
            const payload = {
                semester: parseInt(document.getElementById("acad-semester").value, 10),
                cgpa: Number(document.getElementById("acad-cgpa").value),
                sgpa: cleanOptFloat("acad-sgpa"),
                marks_pct: cleanOptFloat("acad-marks-pct"),
                attendance_pct: Number(document.getElementById("acad-attendance").value || 0),
                active_backlogs: parseInt(document.getElementById("acad-backlogs").value || 0, 10),
                tenth_pct: cleanOptFloat("acad-tenth"),
                twelfth_pct: cleanOptFloat("acad-twelfth"),
                credits_completed: cleanOptInt("acad-credits"),
                remarks: document.getElementById("acad-remarks").value.trim() || null,
                subjects: state.editingSubjects.filter((s) => (s.subject || "").trim() !== ""),
            };

            try {
                const res = await apiRequest(`/admin/students/${state.selectedAcadStudentId}/academics`, {
                    method: "PUT",
                    body: payload,
                });
                state.selectedAcadDetail = res.student;
                populateAcademicEditorFromDetail(res.student);
                loadAllAcademicLedger();
                showToast("Academic record saved to database");
            } catch (err) {
                showToast(`Save failed: ${err.message}`, "error");
            }
        });

        // Ledger search
        let ledgerTimer = null;
        document.getElementById("acad-all-search")?.addEventListener("input", () => {
            clearTimeout(ledgerTimer);
            ledgerTimer = setTimeout(loadAllAcademicLedger, 250);
        });

        // Skill tags & Certifications builders
        document.getElementById("btn-add-skill-tag")?.addEventListener("click", () => {
            const inp = document.getElementById("sk-new-tag-input");
            const val = (inp.value || "").trim();
            if (!val) return;
            if (!state.editingSkillTags.includes(val)) {
                state.editingSkillTags.push(val);
                renderSkillTagsList();
            }
            inp.value = "";
        });

        document.getElementById("btn-add-cert")?.addEventListener("click", () => {
            const name = document.getElementById("cert-name-input").value.trim();
            const issuer = document.getElementById("cert-issuer-input").value.trim();
            const year = document.getElementById("cert-year-input").value.trim();
            if (!name) {
                showToast("Enter a certification name", "error");
                return;
            }
            state.editingCertifications.push({ name, issuer, year: year ? Number(year) : null });
            document.getElementById("cert-name-input").value = "";
            document.getElementById("cert-issuer-input").value = "";
            document.getElementById("cert-year-input").value = "";
            renderCertsList();
        });

        // Save Skills & Platforms
        document.getElementById("acad-skills-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            if (!state.selectedAcadStudentId) {
                showToast("Select a student first", "error");
                return;
            }
            const payload = {
                skills: {
                    dsa_score: Number(document.getElementById("sk-dsa").value || 0),
                    python_prof: Number(document.getElementById("sk-python").value || 0),
                    cpp_prof: Number(document.getElementById("sk-cpp").value || 0),
                    aiml_knowledge: Number(document.getElementById("sk-aiml").value || 0),
                    communication_score: Number(document.getElementById("sk-comm").value || 0),
                    project_count: parseInt(document.getElementById("sk-projects").value || 0, 10),
                    internship_exp: parseInt(document.getElementById("sk-internship").value || 0, 10),
                    total_commits: parseInt(document.getElementById("sk-commits").value || 0, 10),
                    github_repos: parseInt(document.getElementById("sk-repos").value || 0, 10),
                    contest_rating: Number(document.getElementById("sk-rating").value || 0),
                    problems_solved: parseInt(document.getElementById("sk-solved").value || 0, 10),
                    leetcode_easy: parseInt(document.getElementById("sk-lc-easy").value || 0, 10),
                    leetcode_medium: parseInt(document.getElementById("sk-lc-medium").value || 0, 10),
                    leetcode_hard: parseInt(document.getElementById("sk-lc-hard").value || 0, 10),
                    technical_skills: state.editingSkillTags,
                    certifications: state.editingCertifications,
                    certifications_count: state.editingCertifications.length,
                },
                platform_links: {
                    github_username: document.getElementById("sk-github-handle").value.trim() || null,
                    leetcode_username: document.getElementById("sk-leetcode-handle").value.trim() || null,
                },
            };

            try {
                const res = await apiRequest(`/admin/students/${state.selectedAcadStudentId}/skills`, {
                    method: "PUT",
                    body: payload,
                });
                state.selectedAcadDetail = res.student;
                populateSkillsEditorFromDetail(res.student);
                showToast("Technical skills, certifications & platform metrics saved");
            } catch (err) {
                showToast(`Save failed: ${err.message}`, "error");
            }
        });

        // Live GitHub / LeetCode sync
        document.getElementById("btn-sync-student-platforms")?.addEventListener("click", async () => {
            if (!state.selectedAcadStudentId) {
                showToast("Select a student first", "error");
                return;
            }
            const gh = document.getElementById("sk-github-handle").value.trim();
            const lc = document.getElementById("sk-leetcode-handle").value.trim();
            try {
                showToast("Syncing live GitHub & LeetCode stats...");
                await apiRequest(`/admin/students/${state.selectedAcadStudentId}/sync-platforms`, {
                    method: "POST",
                    body: { github_handle: gh, leetcode_username: lc },
                });
                await loadSelectedStudentForAcademics(state.selectedAcadStudentId);
                showToast("Live platform stats synced and saved!");
            } catch (err) {
                showToast(`Sync failed: ${err.message}`, "error");
            }
        });

        // Prediction Filters
        let predTimer = null;
        document.getElementById("pred-search")?.addEventListener("input", () => {
            clearTimeout(predTimer);
            predTimer = setTimeout(loadPredictionsRecords, 250);
        });
        document.getElementById("pred-filter-tier")?.addEventListener("change", loadPredictionsRecords);
        document.getElementById("pred-filter-selected-student")?.addEventListener("change", loadPredictionsRecords);

        // Analytics Filters
        document.getElementById("analytics-filter-branch")?.addEventListener("change", loadAnalyticsView);
        document.getElementById("analytics-filter-cohort")?.addEventListener("change", loadAnalyticsView);

        // Platform Settings Save
        document.getElementById("btn-save-platform-settings")?.addEventListener("click", async () => {
            const payload = {
                settings: {
                    institution_name: document.getElementById("set-institution-name").value.trim(),
                    academic_year: document.getElementById("set-academic-year").value.trim(),
                    min_cgpa_eligibility: document.getElementById("set-min-cgpa").value.trim(),
                    placement_readiness_threshold: document.getElementById("set-readiness-threshold").value.trim(),
                    max_allowed_backlogs: document.getElementById("set-max-backlogs").value.trim(),
                    auto_sync_platforms: document.getElementById("set-auto-sync").checked ? "true" : "false",
                    allow_guest_mode: document.getElementById("set-allow-guest").checked ? "true" : "false",
                },
            };
            try {
                await apiRequest("/admin/settings", { method: "PUT", body: payload });
                await loadSettingsMetadataOnly();
                showToast("Platform settings saved to database");
            } catch (err) {
                showToast(`Save failed: ${err.message}`, "error");
            }
        });

        // Create New Admin
        document.getElementById("admin-create-admin-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const full_name = document.getElementById("new-admin-name").value.trim();
            const email = document.getElementById("new-admin-email").value.trim();
            const password = document.getElementById("new-admin-password").value;
            try {
                await apiRequest("/admin/admins", {
                    method: "POST",
                    body: { full_name, email, password },
                });
                e.target.reset();
                showToast("New administrator account created");
                loadSettingsView();
            } catch (err) {
                showToast(`Failed: ${err.message}`, "error");
            }
        });

        // Change Admin Password
        document.getElementById("admin-change-pw-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const current_password = document.getElementById("pw-current").value;
            const new_password = document.getElementById("pw-new").value;
            try {
                await apiRequest("/admin/auth/password", {
                    method: "PUT",
                    body: { current_password, new_password },
                });
                e.target.reset();
                showToast("Password updated successfully");
            } catch (err) {
                showToast(`Password update failed: ${err.message}`, "error");
            }
        });
    }

    // ── Boot ──────────────────────────────────────────────────────────────────
    document.addEventListener("DOMContentLoaded", () => {
        wireEventListeners();
        verifyAdminSession();
    });
})();
