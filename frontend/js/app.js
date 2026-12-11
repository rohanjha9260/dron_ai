/**
 * DRON AI: Intelligent Student Future & Career Guidance System
 * Core Client-Side Controller, State Engine & Chart.js Visualizer
 *
 * Handles:
 *   - LocalStorage persistence for student demographic, academic, and telemetry data
 *   - Heuristic ML-inspired multi-factor readiness scoring & career vector alignment
 *   - Chart.js instances: Academic Trajectory, Placement Semi-Circle Gauge,
 *     Regression Curves, SHAP Classification Factors, and Skill Radar Match
 *   - Interactive chips, range sliders, demo data pre-fill, and roadmap checklists
 */

// ═══════════════════════════════════════════════════════════════
// Default Demo Student Profile & Heuristic Constants
// ═══════════════════════════════════════════════════════════════
const DEFAULT_STUDENT_PROFILE = {
    fullName: "Rohan Jha",
    cohortYear: "2026",
    currentSem: "Semester 6",
    branch: "Computer Science & Engineering",
    tenthPct: 92.4,
    twelfthPct: 89.6,
    cgpa: 8.65,
    attendancePct: 88.5,
    activeBacklogs: 0,
    technicalSkills: ["Python", "DSA", "C/C++", "SQL", "AI/ML", "Web Dev"],
    softSkills: {
        communication: 76,
        problemSolving: 88,
        leadership: 72,
        adaptability: 82,
    },
    projectsCount: 4,
    internshipsCount: 1,
    certificationsCount: 3,
    hackathonsCount: 2,
    githubUrl: "https://github.com/rohanjha9260",
    leetcodeUrl: "https://leetcode.com/u/rohanjha9260",
    historicalSemesters: [8.10, 8.35, 8.50, 8.90, 8.65],
    predictedNextCgpa: 8.85,
    totalCommits: 184,
    problemsSolved: 242,
    contestRating: 1640,
    lastUpdated: new Date().toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }),
};

// ═══════════════════════════════════════════════════════════════
// State Management Helpers (localStorage)
// ═══════════════════════════════════════════════════════════════
function getStudentProfile() {
    try {
        const stored = localStorage.getItem("dron_student_profile");
        if (stored) {
            const parsed = JSON.parse(stored);
            return { ...DEFAULT_STUDENT_PROFILE, ...parsed };
        }
    } catch (e) {
        console.warn("Could not read student profile from localStorage:", e);
    }
    return { ...DEFAULT_STUDENT_PROFILE };
}

function saveStudentProfile(profile) {
    try {
        const updated = {
            ...profile,
            lastUpdated: new Date().toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }),
        };
        localStorage.setItem("dron_student_profile", JSON.stringify(updated));
        return updated;
    } catch (e) {
        console.error("Could not write student profile to localStorage:", e);
        return profile;
    }
}

// ═══════════════════════════════════════════════════════════════
// Live Backend & ML Inference Engine Client
// ═══════════════════════════════════════════════════════════════

function getApiBaseUrl() {
    if (typeof API_BASE_URL !== "undefined" && API_BASE_URL) {
        return API_BASE_URL;
    }
    if (window.API_BASE_URL) {
        return window.API_BASE_URL;
    }
    const isLocalStatic = window.location.port === "8000" || window.location.port === "5500" || window.location.port === "3000";
    if (!isLocalStatic && window.location.origin && window.location.origin.startsWith("http")) {
        return "/api";
    }
    return "http://localhost:5000/api";
}

let inFlightAuthPromise = null;

async function fetchWithTimeout(resource, options = {}, timeoutMs = 4000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        const response = await fetch(resource, {
            ...options,
            signal: controller.signal,
        });
        clearTimeout(timer);
        return response;
    } catch (err) {
        clearTimeout(timer);
        throw err;
    }
}

async function getAuthToken() {
    let token = localStorage.getItem("dron_ai_token");
    if (token) return token;

    // Do not auto-authenticate on public landing/login/legal pages
    const path = window.location.pathname;
    const isPublic = path.endsWith("index.html") || path.endsWith("login.html") || path === "/" || path.endsWith("privacy.html") || path.endsWith("terms.html") || path.endsWith("cookies.html");
    if (isPublic) {
        return null;
    }

    if (inFlightAuthPromise) {
        return inFlightAuthPromise;
    }

    inFlightAuthPromise = (async () => {
        try {
            const baseUrl = getApiBaseUrl();
            const res = await fetchWithTimeout(`${baseUrl}/auth/guest`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({}),
            }, 4000);
            if (res.ok) {
                const data = await res.json();
                if (data.access_token) {
                    localStorage.setItem("dron_ai_token", data.access_token);
                    localStorage.setItem("dron_student_id", data.student_id);
                    return data.access_token;
                }
            }
        } catch (e) {
            console.warn("Guest authentication offline:", e);
        } finally {
            inFlightAuthPromise = null;
        }
        return null;
    })();

    return inFlightAuthPromise;
}

async function apiCall(endpoint, method = "GET", body = null, allowReauth = true) {
    const baseUrl = getApiBaseUrl();
    let token = await getAuthToken();
    const headers = { "Content-Type": "application/json", "Accept": "application/json" };
    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }

    try {
        let res = await fetchWithTimeout(`${baseUrl}${endpoint}`, {
            method,
            headers,
            body: body ? JSON.stringify(body) : undefined,
        }, 4000);

        if (res.status === 401 && allowReauth) {
            localStorage.removeItem("dron_ai_token");
            token = await getAuthToken();
            if (token) {
                if (typeof syncProfileToBackend === "function" && typeof getStudentProfile === "function") {
                    await syncProfileToBackend(getStudentProfile(), false);
                }
                return await apiCall(endpoint, method, body, false);
            }
        }

        if (res.ok) {
            return await res.json();
        }
    } catch (err) {
        console.warn(`API call error for ${endpoint}:`, err);
    }
    return null;
}

async function syncProfileToBackend(profile, allowReauth = true) {
    const semIndex = parseInt(String(profile.currentSem || "6").replace(/\D/g, "")) || 6;
    const skillsList = Array.isArray(profile.technicalSkills) ? profile.technicalSkills : [];
    const soft = profile.softSkills || {};

    const toFinite = (val, fallback) => {
        const num = Number(val);
        return Number.isFinite(num) ? num : fallback;
    };

    const techStack = Array.isArray(profile.techStack) ? profile.techStack : [];
    const levelToScore = { Basic: 45.0, Advanced: 80.0, Master: 95.0 };
    const getTechScore = (matchFn, skillTag, fallbackActive, fallbackInactive) => {
        const entry = techStack.find(matchFn);
        if (entry && levelToScore[entry.level]) return levelToScore[entry.level];
        return skillsList.includes(skillTag) ? fallbackActive : fallbackInactive;
    };
    const dsaSolved = Math.max(0, Math.round(toFinite(profile.problemsSolved, 240)));
    const derivedDsaScore = Math.min(100, Math.max(20, Math.round((dsaSolved / 300) * 100)));

    const payload = {
        academics: [
            {
                semester: semIndex,
                cgpa: Math.min(10, Math.max(0, toFinite(profile.cgpa, 8.0))),
                attendance_pct: Math.min(100, Math.max(0, toFinite(profile.attendancePct, 85.0))),
                active_backlogs: Math.max(0, Math.round(toFinite(profile.activeBacklogs, 0))),
                tenth_pct: profile.tenthPct !== undefined && profile.tenthPct !== "" ? Math.min(100, Math.max(0, toFinite(profile.tenthPct, 0))) : undefined,
                twelfth_pct: profile.twelfthPct !== undefined && profile.twelfthPct !== "" ? Math.min(100, Math.max(0, toFinite(profile.twelfthPct, 0))) : undefined,
            }
        ],
        skills: {
            dsa_score: derivedDsaScore,
            python_prof: getTechScore((t) => /python/i.test(t.name), "Python", 90.0, 40.0),
            cpp_prof: getTechScore((t) => /c\+\+/i.test(t.name), "C/C++", 80.0, 35.0),
            aiml_knowledge: getTechScore((t) => /ai|ml|genai|langchain/i.test(t.name), "AI/ML", 85.0, 30.0),
            communication_score: Math.min(100, Math.max(0, toFinite(soft.communication, 75.0))),
            total_commits: Math.max(0, Math.round(toFinite(profile.totalCommits, 180))),
            problems_solved: dsaSolved,
            contest_rating: Math.max(0, toFinite(profile.contestRating, 1550.0)),
            project_count: Math.max(0, Math.round(toFinite(profile.projectsCount, 4))),
            internship_exp: Math.max(0, Math.round(toFinite(profile.internshipsCount, 0)) * 3),
            technical_skills: skillsList,
            certifications_count: Math.max(0, Math.round(toFinite(profile.certificationsCount, 0))),
        }
    };

    if (profile.fullName && String(profile.fullName).trim()) {
        payload.full_name = String(profile.fullName).trim();
    }
    if (profile.branch && String(profile.branch).trim()) {
        payload.academic_branch = String(profile.branch).trim();
    }
    const cohortNum = parseInt(profile.cohortYear, 10);
    if (Number.isFinite(cohortNum) && cohortNum >= 1900 && cohortNum <= 2100) {
        payload.cohort_year = cohortNum;
    }

    if (profile.githubUrl || profile.leetcodeUrl) {
        payload.platform_links = {
            github_handle: profile.githubUrl ? profile.githubUrl.split("/").filter(Boolean).pop() : undefined,
            leetcode_username: profile.leetcodeUrl ? profile.leetcodeUrl.split("/").filter(Boolean).pop() : undefined,
        };
    }

    try {
        const result = await apiCall("/users/profile", "PUT", payload, allowReauth);
        return result;
    } catch (err) {
        console.warn("Could not sync profile to backend:", err);
        return null;
    }
}

// ═══════════════════════════════════════════════════════════════
// Multi-Factor Quantitative Intelligence Calculations
// ═══════════════════════════════════════════════════════════════

/**
 * Calculate placement readiness probability (0 - 100%)
 * Multi-factor heuristic synthesizing academic GPA, technical depth,
 * soft skills, and project/telemetry exposure.
 */
function calculatePlacementReadiness(profile) {
    const cgpaScore = Math.min(10, Math.max(0, Number(profile.cgpa) || 0)) * 10; // max 100
    const attendanceFactor = Math.min(100, Math.max(0, Number(profile.attendancePct) || 0));
    const backlogPenalty = Math.max(0, (Number(profile.activeBacklogs) || 0) * 15);

    // Academic Pillar (30%)
    const academicPillar = Math.max(0, (cgpaScore * 0.7 + attendanceFactor * 0.3) - backlogPenalty);

    // Technical Skills Pillar (30%)
    const skillCount = Array.isArray(profile.technicalSkills) ? profile.technicalSkills.length : 4;
    const techPillar = Math.min(100, skillCount * 14 + (profile.technicalSkills?.includes("DSA") ? 18 : 0));

    // Professional Experience Pillar (25%)
    const projScore = Math.min(100, (Number(profile.projectsCount) || 0) * 20);
    const internScore = Math.min(100, (Number(profile.internshipsCount) || 0) * 35);
    const hackScore = Math.min(100, (Number(profile.hackathonsCount) || 0) * 15);
    const expPillar = Math.min(100, projScore * 0.4 + internScore * 0.45 + hackScore * 0.15);

    // Soft Skills Pillar (15%)
    const soft = profile.softSkills || {};
    const softPillar = ((Number(soft.communication) || 70) + (Number(soft.problemSolving) || 75) + (Number(soft.leadership) || 70)) / 3;

    const rawReadiness = (academicPillar * 0.30) + (techPillar * 0.30) + (expPillar * 0.25) + (softPillar * 0.15);
    return Math.min(98, Math.max(42, Math.round(rawReadiness)));
}

/**
 * Calculate ranked career match alignment using Cosine Vector proximity.
 */
function calculateCareerMatches(profile) {
    const skills = new Set(profile.technicalSkills || []);
    const hasPython = skills.has("Python");
    const hasAIML = skills.has("AI/ML");
    const hasSQL = skills.has("SQL");
    const hasDSA = skills.has("DSA");
    const hasWeb = skills.has("Web Dev");
    const hasJava = skills.has("Java");
    const hasCpp = skills.has("C/C++");

    const cgpa = Number(profile.cgpa) || 8.0;

    let dataEngScore = 70 + (hasPython ? 8 : 0) + (hasSQL ? 7 : 0) + (hasAIML ? 3 : 0);
    let mlEngScore = 65 + (hasAIML ? 10 : 0) + (hasPython ? 5 : 0) + (hasDSA ? 2 : 0);
    let backendScore = 64 + (hasDSA ? 6 : 0) + (hasSQL ? 3 : 0) + (hasJava || hasCpp || hasPython ? 2 : 0);
    let fullstackScore = 60 + (hasWeb ? 10 : 0) + (hasSQL ? 3 : 0) + (hasPython || hasJava ? 2 : 0);

    if (cgpa >= 8.5) {
        dataEngScore += 2;
        mlEngScore += 3;
    }

    const matches = [
        {
            role: "Data Engineer",
            matchPct: Math.min(96, Math.max(65, dataEngScore)),
            tag: "Top Match",
            rankClass: "rank-1",
            fillClass: "fill-cyan",
            description: "High alignment with Python, relational data pipelines, and SQL metrics.",
        },
        {
            role: "Machine Learning Engineer",
            matchPct: Math.min(94, Math.max(60, mlEngScore)),
            tag: "Strong Fit",
            rankClass: "rank-2",
            fillClass: "fill-purple",
            description: "Solid theoretical aptitude; recommended milestone: Model serving & MLOps.",
        },
        {
            role: "Backend Developer",
            matchPct: Math.min(92, Math.max(55, backendScore)),
            tag: "Viable Pathway",
            rankClass: "rank-3",
            fillClass: "fill-slate",
            description: "Proficient algorithms foundation with REST architecture competencies.",
        },
        {
            role: "Full Stack Developer",
            matchPct: Math.min(90, Math.max(50, fullstackScore)),
            tag: "Alternative",
            rankClass: "rank-3",
            fillClass: "fill-slate",
            description: "Front-to-back integration capabilities with reactive components.",
        }
    ];

    matches.sort((a, b) => b.matchPct - a.matchPct);
    return matches;
}

// ═══════════════════════════════════════════════════════════════
// Common UI Hydration (Header, Sidebar, User Initials)
// ═══════════════════════════════════════════════════════════════
function hydrateCommonUI(profile) {
    if (!profile) return;

    // 1. Header Greeting & User Avatar
    const greetingEl = document.getElementById("header-greeting-name");
    if (greetingEl) {
        greetingEl.textContent = profile.fullName ? profile.fullName.split(" ")[0] : "Student";
    }

    const sidebarNameEl = document.getElementById("sidebar-user-name");
    if (sidebarNameEl) {
        sidebarNameEl.textContent = profile.fullName || "Student Profile";
    }

    const sidebarRoleEl = document.getElementById("sidebar-user-role");
    if (sidebarRoleEl && profile.branch) {
        sidebarRoleEl.textContent = `${profile.branch} '${(profile.cohortYear || "2026").slice(-2)}`;
    }

    const sidebarMetaEl = document.getElementById("sidebar-user-meta");
    if (sidebarMetaEl) {
        sidebarMetaEl.textContent = `${profile.currentSem} • ${profile.cohortYear || "2026"}`;
    }

    const avatarEl = document.getElementById("sidebar-user-avatar");
    if (avatarEl) {
        const initials = (profile.fullName || "Student")
            .trim()
            .split(/\s+/)
            .map((n) => n[0])
            .join("")
            .substring(0, 2)
            .toUpperCase();
        avatarEl.textContent = initials || "ST";
    }

    // 2. Semester & Status Badges in Header
    const semBadge = document.getElementById("header-sem-badge");
    if (semBadge) {
        semBadge.textContent = profile.currentSem || "Semester 6";
    }

    const updatedBadge = document.getElementById("header-updated-badge");
    if (updatedBadge) {
        updatedBadge.textContent = profile.lastUpdated || "Recently";
    }

    // 3. Mobile Navigation Drawer Toggle
    const toggleBtn = document.getElementById("mobile-nav-toggle");
    const sidebar = document.querySelector(".app-sidebar");
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    // 4. Initialize Instagram-Style Profile & Settings Bar (Top Header Far Right)
    initInstagramSettingsBar(profile);
}

// ═══════════════════════════════════════════════════════════════
// Instagram-Style Profile, Settings & Multi-Account Controller
// ═══════════════════════════════════════════════════════════════
const DEFAULT_SAVED_ACCOUNTS = [];

function getSavedAccounts() {
    try {
        const stored = localStorage.getItem("dron_saved_accounts");
        if (stored) {
            const parsed = JSON.parse(stored);
            if (Array.isArray(parsed) && parsed.length > 0) return parsed;
        }
    } catch (e) {
        console.warn("Could not read saved accounts:", e);
    }
    localStorage.setItem("dron_saved_accounts", JSON.stringify(DEFAULT_SAVED_ACCOUNTS));
    return DEFAULT_SAVED_ACCOUNTS;
}

function saveAccountsList(accounts) {
    try {
        localStorage.setItem("dron_saved_accounts", JSON.stringify(accounts));
    } catch (e) {
        console.error("Could not persist saved accounts:", e);
    }
}

function showInstagramToast(message, type = "success") {
    let toast = document.getElementById("ig-toast-notification");
    if (!toast) {
        toast = document.createElement("div");
        toast.id = "ig-toast-notification";
        toast.className = "toast-notification";
        document.body.appendChild(toast);
    }
    const icon = type === "error"
        ? '<i class="fa-solid fa-circle-exclamation" style="color: #EF4444;"></i>'
        : '<i class="fa-solid fa-circle-check" style="color: #22C55E;"></i>';
    toast.innerHTML = `<span class="toast-icon">${icon}</span> <span>${message}</span>`;
    toast.classList.add("show");
    setTimeout(() => {
        toast.classList.remove("show");
    }, 3200);
}

function initInstagramSettingsBar(profile) {
    if (!profile) return;

    // 1. Locate or create wrapper in header-right
    let wrapper = document.getElementById("instagram-settings-wrapper");
    if (!wrapper) {
        const headerRight = document.querySelector(".header-right");
        if (!headerRight) return;
        wrapper = document.createElement("div");
        wrapper.id = "instagram-settings-wrapper";
        wrapper.className = "instagram-settings-wrapper";
        headerRight.appendChild(wrapper);
    }

    // 2. Compute initials & display names
    const fullName = profile.fullName || "Student Profile";
    const firstName = fullName.trim().split(/\s+/)[0] || "Student";
    const initials = fullName
        .trim()
        .split(/\s+/)
        .map((n) => n[0])
        .join("")
        .substring(0, 2)
        .toUpperCase() || "ST";

    const savedAccounts = getSavedAccounts();
    const activeEmail = localStorage.getItem("dron_active_account_email") || profile.email || "rohan@dron.ai";

    // Synchronize active account entry with current profile full name
    const activeIdx = savedAccounts.findIndex((acc) => acc.email.toLowerCase() === activeEmail.toLowerCase());
    if (activeIdx !== -1) {
        savedAccounts[activeIdx].fullName = fullName;
        savedAccounts[activeIdx].avatar = initials;
        saveAccountsList(savedAccounts);
    }

    // 3. Render Trigger & Dropdown HTML inside wrapper
    wrapper.innerHTML = `
        <button type="button" class="instagram-settings-trigger" id="instagram-settings-trigger" aria-label="Open Settings and Account Switcher" title="Accounts & Settings" aria-expanded="false">
            <div class="instagram-avatar-ring">
                <div class="instagram-avatar-thumb" id="ig-header-avatar">${initials}</div>
            </div>
            <div class="instagram-trigger-text">
                <span class="instagram-trigger-name" id="ig-header-name">${firstName}</span>
                <i class="fa-solid fa-chevron-down instagram-trigger-caret" id="ig-trigger-caret"></i>
            </div>
            <div class="instagram-gear-pill" title="Platform Settings">
                <i class="fa-solid fa-gear"></i>
            </div>
        </button>

        <div class="instagram-settings-dropdown" id="instagram-settings-dropdown" role="menu">
            <div class="ig-dropdown-header">
                <div class="ig-dropdown-title">
                    <i class="fa-brands fa-instagram" style="color: #E1306C; font-size: 1rem;"></i>
                    <span>Account &amp; Settings</span>
                </div>
                <button type="button" class="ig-btn-close" id="ig-btn-close-dropdown" aria-label="Close menu">
                    <i class="fa-solid fa-xmark"></i>
                </button>
            </div>

            <!-- Active User Profile Card with Instagram Story Gradient Ring -->
            <div class="ig-active-user-card">
                <div class="ig-user-header-row">
                    <div class="ig-big-avatar-ring">
                        <div class="ig-big-avatar-thumb" id="ig-menu-avatar">${initials}</div>
                    </div>
                    <div class="ig-user-details">
                        <div class="ig-user-fullname" id="ig-menu-fullname">${fullName}</div>
                        <div class="ig-user-email" id="ig-menu-email">${activeEmail}</div>
                        <div class="ig-user-badge-row">
                            <span class="ig-status-pill">
                                <i class="fa-solid fa-circle-check"></i>
                                <span>Active</span>
                            </span>
                        </div>
                    </div>
                </div>

                <!-- Inline Name Editor (Instagram Style) -->
                <div class="ig-name-editor-box" id="ig-name-editor-box">
                    <label class="ig-editor-label" for="ig-name-input">Change Full Name</label>
                    <input type="text" id="ig-name-input" class="ig-editor-input" value="${fullName}" placeholder="Enter full name" maxlength="60">
                    <div class="ig-editor-actions">
                        <button type="button" class="ig-btn-cancel" id="ig-cancel-name-btn">Cancel</button>
                        <button type="button" class="ig-btn-save" id="ig-save-name-btn">
                            <i class="fa-solid fa-check"></i> Save
                        </button>
                    </div>
                </div>
            </div>

            <!-- Switch Accounts Section -->
            <div class="ig-section-label">
                <span>Switch Accounts</span>
                <span style="font-size: 0.65rem; color: #3B82F6; font-weight: 600;">INSTANT</span>
            </div>
            <div class="ig-accounts-list" id="ig-accounts-list">
                <!-- Injected below -->
            </div>

            <!-- Menu Actions -->
            <div class="ig-menu-actions">
                <button type="button" class="ig-menu-item" id="ig-btn-open-add-account">
                    <i class="fa-solid fa-user-plus" style="color: #3B82F6;"></i>
                    <span>Log In to Existing Account</span>
                </button>
                <button type="button" class="ig-menu-item" id="ig-btn-open-create-account">
                    <i class="fa-solid fa-circle-plus" style="color: #10B981;"></i>
                    <span>Create New Account</span>
                </button>
                <a href="input.html" class="ig-menu-item" id="ig-btn-edit-profile">
                    <i class="fa-solid fa-user-pen" style="color: #F59E0B;"></i>
                    <span>Edit Profile</span>
                </a>
                <a href="settings.html" class="ig-menu-item">
                    <i class="fa-solid fa-gear" style="color: #6366F1;"></i>
                    <span>Settings &amp; Preferences</span>
                </a>
                <a href="admin.html?reauth=1" class="ig-menu-item" id="ig-btn-admin-portal">
                    <i class="fa-solid fa-shield-halved" style="color: #16A34A;"></i>
                    <span>Admin Dashboard</span>
                </a>
            </div>

            <!-- Footer Logout -->
            <div class="ig-menu-actions" style="border-top: 1px solid #F1F5F9; padding-top: 4px;">
                <button type="button" class="ig-menu-item danger" id="ig-btn-logout-current">
                    <i class="fa-solid fa-right-from-bracket"></i>
                    <span>Log Out (${firstName})</span>
                </button>
            </div>
        </div>
    `;

    // 4. Render Accounts List
    const accountsListContainer = document.getElementById("ig-accounts-list");
    if (accountsListContainer) {
        accountsListContainer.innerHTML = savedAccounts.map((acc) => {
            const isActive = acc.email.toLowerCase() === activeEmail.toLowerCase();
            return `
                <div class="ig-account-row ${isActive ? "active" : ""}" data-email="${acc.email}">
                    <div class="ig-account-row-left">
                        <div class="ig-mini-avatar" style="${isActive ? "background: linear-gradient(135deg, #22C55E, #16A34A);" : "background: #334155;"}">
                            ${acc.avatar || acc.fullName.substring(0, 2).toUpperCase()}
                        </div>
                        <div class="ig-account-info">
                            <div class="ig-account-name">${acc.fullName}</div>
                            <div class="ig-account-role">${acc.email}</div>
                        </div>
                    </div>
                    ${isActive
                        ? '<i class="fa-solid fa-circle-check ig-account-active-check" title="Currently Active"></i>'
                        : '<span class="ig-btn-switch-pill"><i class="fa-solid fa-arrow-right-arrow-left"></i> Switch</span>'
                    }
                </div>
            `;
        }).join("");

        // Attach switch handlers to inactive accounts
        accountsListContainer.querySelectorAll(".ig-account-row").forEach((row) => {
            row.addEventListener("click", () => {
                const email = row.getAttribute("data-email");
                if (email && email.toLowerCase() !== activeEmail.toLowerCase()) {
                    performAccountSwitch(email);
                }
            });
        });
    }

    // 5. Injected Modal Windows (Add Existing Account & Create New Account)
    injectInstagramModals();

    // 6. Setup Interaction Handlers
    const trigger = document.getElementById("instagram-settings-trigger");
    const dropdown = document.getElementById("instagram-settings-dropdown");
    const closeBtn = document.getElementById("ig-btn-close-dropdown");

    if (trigger && dropdown) {
        trigger.addEventListener("click", (e) => {
            e.stopPropagation();
            const isOpen = dropdown.classList.contains("show");
            if (isOpen) {
                dropdown.classList.remove("show");
                trigger.classList.remove("active");
                trigger.setAttribute("aria-expanded", "false");
            } else {
                dropdown.classList.add("show");
                trigger.classList.add("active");
                trigger.setAttribute("aria-expanded", "true");
            }
        });

        if (closeBtn) {
            closeBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                dropdown.classList.remove("show");
                trigger.classList.remove("active");
                trigger.setAttribute("aria-expanded", "false");
            });
        }

        // Close on click outside
        document.addEventListener("click", (e) => {
            if (!wrapper.contains(e.target)) {
                dropdown.classList.remove("show");
                trigger.classList.remove("active");
                trigger.setAttribute("aria-expanded", "false");
            }
        });

        // Close on Escape
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                dropdown.classList.remove("show");
                trigger.classList.remove("active");
                trigger.setAttribute("aria-expanded", "false");
                closeAllModals();
            }
        });
    }

    // 7. Inline Name Editor Handlers
    const toggleEditBtn = document.getElementById("ig-toggle-edit-name-btn");
    const editBox = document.getElementById("ig-name-editor-box");
    const cancelEditBtn = document.getElementById("ig-cancel-name-btn");
    const saveEditBtn = document.getElementById("ig-save-name-btn");
    const nameInput = document.getElementById("ig-name-input");

    if (toggleEditBtn && editBox) {
        toggleEditBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            editBox.classList.toggle("show");
            if (editBox.classList.contains("show") && nameInput) {
                nameInput.focus();
                nameInput.select();
            }
        });
    }

    if (cancelEditBtn && editBox) {
        cancelEditBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            editBox.classList.remove("show");
        });
    }

    if (saveEditBtn && nameInput) {
        saveEditBtn.addEventListener("click", async (e) => {
            e.stopPropagation();
            const newName = nameInput.value.trim();
            if (!newName) {
                showInstagramToast("Name cannot be empty", "error");
                return;
            }

            saveEditBtn.disabled = true;
            saveEditBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Saving...`;

            try {
                // Update local profile object
                profile.fullName = newName;
                saveStudentProfile(profile);

                // Update saved accounts list
                const accounts = getSavedAccounts();
                const newInitials = newName
                    .trim()
                    .split(/\s+/)
                    .map((n) => n[0])
                    .join("")
                    .substring(0, 2)
                    .toUpperCase() || "ST";

                const matchIdx = accounts.findIndex((a) => a.email.toLowerCase() === activeEmail.toLowerCase());
                if (matchIdx !== -1) {
                    accounts[matchIdx].fullName = newName;
                    accounts[matchIdx].avatar = newInitials;
                    saveAccountsList(accounts);
                }

                // Live update all DOM elements displaying the name and initials
                const first = newName.trim().split(/\s+/)[0];
                const headerNameEl = document.getElementById("ig-header-name");
                if (headerNameEl) headerNameEl.textContent = first;

                const menuFullNameEl = document.getElementById("ig-menu-fullname");
                if (menuFullNameEl) menuFullNameEl.textContent = newName;

                const headerAvatarEl = document.getElementById("ig-header-avatar");
                if (headerAvatarEl) headerAvatarEl.textContent = newInitials;

                const menuAvatarEl = document.getElementById("ig-menu-avatar");
                if (menuAvatarEl) menuAvatarEl.textContent = newInitials;

                const greetingNameEl = document.getElementById("header-greeting-name");
                if (greetingNameEl) greetingNameEl.textContent = first;

                const sidebarNameEl = document.getElementById("sidebar-user-name");
                if (sidebarNameEl) sidebarNameEl.textContent = newName;

                const sidebarAvatarEl = document.getElementById("sidebar-user-avatar");
                if (sidebarAvatarEl) sidebarAvatarEl.textContent = newInitials;

                // Send background update to backend API if token exists
                const token = localStorage.getItem("dron_ai_token");
                if (token) {
                    const baseUrl = getApiBaseUrl();
                    fetchWithTimeout(`${baseUrl}/users/profile`, {
                        method: "PUT",
                        headers: {
                            "Content-Type": "application/json",
                            "Authorization": `Bearer ${token}`
                        },
                        body: JSON.stringify({ full_name: newName })
                    }, 3000).catch((err) => console.warn("Backend profile sync notice:", err));
                }

                showInstagramToast(`✓ Name updated to "${newName}"!`);
                if (editBox) editBox.classList.remove("show");
            } catch (err) {
                console.error("Failed to update name:", err);
                showInstagramToast("Failed to update name", "error");
            } finally {
                saveEditBtn.disabled = false;
                saveEditBtn.innerHTML = `<i class="fa-solid fa-check"></i> Save`;
            }
        });
    }

    // 8. Open Modals Handlers
    const btnOpenAdd = document.getElementById("ig-btn-open-add-account");
    if (btnOpenAdd) {
        btnOpenAdd.addEventListener("click", (e) => {
            e.stopPropagation();
            if (dropdown) dropdown.classList.remove("show");
            if (trigger) trigger.classList.remove("active");
            openModal("ig-add-account-modal");
        });
    }

    const btnOpenCreate = document.getElementById("ig-btn-open-create-account");
    if (btnOpenCreate) {
        btnOpenCreate.addEventListener("click", (e) => {
            e.stopPropagation();
            if (dropdown) dropdown.classList.remove("show");
            if (trigger) trigger.classList.remove("active");
            openModal("ig-create-account-modal");
        });
    }

    // 9. Logout Handlers
    const btnLogoutCurrent = document.getElementById("ig-btn-logout-current");
    if (btnLogoutCurrent) {
        btnLogoutCurrent.addEventListener("click", (e) => {
            e.stopPropagation();
            localStorage.removeItem("dron_ai_token");
            localStorage.removeItem("dron_is_guest");
            showInstagramToast("Logged out successfully");
            setTimeout(() => {
                window.location.href = "login.html";
            }, 600);
        });
    }

    const btnLogoutAll = document.getElementById("ig-btn-logout-all");
    if (btnLogoutAll) {
        btnLogoutAll.addEventListener("click", (e) => {
            e.stopPropagation();
            localStorage.removeItem("dron_ai_token");
            localStorage.removeItem("dron_is_guest");
            localStorage.removeItem("dron_active_account_email");
            showInstagramToast("Logged out of all accounts");
            setTimeout(() => {
                window.location.href = "login.html";
            }, 600);
        });
    }
}

// ═══════════════════════════════════════════════════════════════
// Account Switcher Core Action
// ═══════════════════════════════════════════════════════════════
async function performAccountSwitch(targetEmail) {
    const accounts = getSavedAccounts();
    const account = accounts.find((a) => a.email.toLowerCase() === targetEmail.toLowerCase());
    if (!account) return;

    if (!account.tempPassword) {
        openModal("ig-add-account-modal");
        const emailInput = document.getElementById("ig-add-email");
        if (emailInput) emailInput.value = targetEmail;
        return;
    }

    showInstagramToast(`Switching to ${account.fullName}...`);

    try {
        const baseUrl = getApiBaseUrl();
        const password = account.tempPassword;

        const res = await fetchWithTimeout(`${baseUrl}/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: targetEmail, password: password })
        }, 4000);

        if (res.ok) {
            const data = await res.json();
            if (data.access_token) {
                localStorage.setItem("dron_ai_token", data.access_token);
                localStorage.setItem("dron_active_account_email", targetEmail);

                // Fetch target user's profile
                const profRes = await fetchWithTimeout(`${baseUrl}/users/profile`, {
                    headers: { "Authorization": `Bearer ${data.access_token}` }
                }, 3000);

                if (profRes.ok) {
                    const profData = await profRes.json();
                    if (profData.user) {
                        const curProfile = getStudentProfile();
                        curProfile.fullName = profData.user.full_name || account.fullName;
                        curProfile.branch = profData.user.academic_branch || account.branch;
                        curProfile.cohortYear = String(profData.user.cohort_year || account.cohortYear || 2026);
                        saveStudentProfile(curProfile);
                    }
                } else {
                    const curProfile = getStudentProfile();
                    curProfile.fullName = account.fullName;
                    curProfile.branch = account.branch;
                    saveStudentProfile(curProfile);
                }

                setTimeout(() => {
                    window.location.reload();
                }, 500);
                return;
            }
        }
    } catch (e) {
        console.warn("Backend login switch fallback:", e);
    }

    // Client-side fallback if backend call timed out
    const curProfile = getStudentProfile();
    curProfile.fullName = account.fullName;
    curProfile.branch = account.branch;
    localStorage.setItem("dron_active_account_email", targetEmail);
    saveStudentProfile(curProfile);

    setTimeout(() => {
        window.location.reload();
    }, 500);
}

// ═══════════════════════════════════════════════════════════════
// Modals Injection (Add Existing Account & Create New Account)
// ═══════════════════════════════════════════════════════════════
function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
        modal.classList.add("show");
        const firstInput = modal.querySelector("input");
        if (firstInput) firstInput.focus();
    }
}

function closeAllModals() {
    document.querySelectorAll(".ig-modal-overlay").forEach((modal) => {
        modal.classList.remove("show");
    });
}

function injectInstagramModals() {
    if (document.getElementById("ig-modals-container")) return;

    const container = document.createElement("div");
    container.id = "ig-modals-container";
    container.innerHTML = `
        <!-- Modal 1: Add Existing Account -->
        <div class="ig-modal-overlay" id="ig-add-account-modal">
            <div class="ig-modal-card" role="dialog" aria-modal="true" aria-labelledby="modal-add-title">
                <div class="ig-modal-header">
                    <h3 id="modal-add-title"><i class="fa-solid fa-user-plus" style="color: #3B82F6;"></i> Log In to Existing Account</h3>
                    <button type="button" class="ig-btn-close" onclick="closeAllModals()" aria-label="Close dialog"><i class="fa-solid fa-xmark"></i></button>
                </div>
                <div class="ig-modal-body">
                    <form id="ig-add-account-form">
                        <div id="ig-add-error" class="ig-modal-error"></div>
                        <div class="ig-form-group">
                            <label for="ig-add-email">Email Address</label>
                            <input type="email" id="ig-add-email" placeholder="student@dron.ai" required>
                        </div>
                        <div class="ig-form-group">
                            <label for="ig-add-password">Password</label>
                            <input type="password" id="ig-add-password" placeholder="••••••••" required>
                        </div>
                        <div class="ig-modal-footer">
                            <button type="button" class="btn btn-outline btn-small" onclick="closeAllModals()">Cancel</button>
                            <button type="submit" id="ig-add-submit-btn" class="btn btn-primary btn-small">
                                <i class="fa-solid fa-arrow-right-to-bracket"></i> Sign In &amp; Add
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>

        <!-- Modal 2: Create New Account (Instagram Style Sign Up) -->
        <div class="ig-modal-overlay" id="ig-create-account-modal">
            <div class="ig-modal-card" role="dialog" aria-modal="true" aria-labelledby="modal-create-title">
                <div class="ig-modal-header">
                    <h3 id="modal-create-title"><i class="fa-solid fa-circle-plus" style="color: #10B981;"></i> Create New Account</h3>
                    <button type="button" class="ig-btn-close" onclick="closeAllModals()" aria-label="Close dialog"><i class="fa-solid fa-xmark"></i></button>
                </div>
                <div class="ig-modal-body">
                    <form id="ig-create-account-form">
                        <div id="ig-create-error" class="ig-modal-error"></div>
                        <div class="ig-form-group">
                            <label for="ig-reg-name">Full Name</label>
                            <input type="text" id="ig-reg-name" placeholder="e.g., Ananya Gupta" required>
                        </div>
                        <div class="ig-form-group">
                            <label for="ig-reg-email">Email Address</label>
                            <input type="email" id="ig-reg-email" placeholder="ananya@university.edu" required>
                        </div>
                        <div class="ig-form-group">
                            <label for="ig-reg-password">Password (min 6 characters)</label>
                            <input type="password" id="ig-reg-password" placeholder="••••••••" minlength="6" required>
                        </div>
                        <div class="ig-form-group">
                            <label for="ig-reg-branch">Academic Branch</label>
                            <select id="ig-reg-branch">
                                <option value="Computer Science & Engineering">Computer Science &amp; Engineering</option>
                                <option value="Information Technology">Information Technology</option>
                                <option value="Data Science & AI">Data Science &amp; AI</option>
                                <option value="Electronics & Communication">Electronics &amp; Communication</option>
                                <option value="Mechanical Engineering">Mechanical Engineering</option>
                            </select>
                        </div>
                        <div class="ig-modal-footer">
                            <button type="button" class="btn btn-outline btn-small" onclick="closeAllModals()">Cancel</button>
                            <button type="submit" id="ig-create-submit-btn" class="btn btn-primary btn-small" style="background: #10B981; border-color: #10B981;">
                                <i class="fa-solid fa-user-plus"></i> Create &amp; Sign In
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    `;
    document.body.appendChild(container);

    // Modal click outside to dismiss
    container.querySelectorAll(".ig-modal-overlay").forEach((overlay) => {
        overlay.addEventListener("click", (e) => {
            if (e.target === overlay) {
                closeAllModals();
            }
        });
    });

    // Handle Add Account Form Submission
    const addForm = document.getElementById("ig-add-account-form");
    if (addForm) {
        addForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const email = document.getElementById("ig-add-email").value.trim();
            const password = document.getElementById("ig-add-password").value;
            const errDiv = document.getElementById("ig-add-error");
            const submitBtn = document.getElementById("ig-add-submit-btn");

            if (!email || !password) return;
            if (errDiv) errDiv.style.display = "none";
            submitBtn.disabled = true;
            submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Authenticating...`;

            try {
                const baseUrl = getApiBaseUrl();
                const res = await fetchWithTimeout(`${baseUrl}/auth/login`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email, password })
                }, 4000);

                const data = await res.json();
                if (!res.ok || !data.access_token) {
                    throw new Error(data.error || "Invalid email or password.");
                }

                // Success
                localStorage.setItem("dron_ai_token", data.access_token);
                localStorage.setItem("dron_active_account_email", email);

                // Fetch profile
                const profRes = await fetchWithTimeout(`${baseUrl}/users/profile`, {
                    headers: { "Authorization": `Bearer ${data.access_token}` }
                }, 3000);

                let studentName = email.split("@")[0];
                let branch = "Engineering";
                if (profRes.ok) {
                    const profData = await profRes.json();
                    if (profData.user && profData.user.full_name) {
                        studentName = profData.user.full_name;
                        branch = profData.user.academic_branch || branch;
                    }
                }

                // Add to saved accounts
                const accounts = getSavedAccounts();
                if (!accounts.some((a) => a.email.toLowerCase() === email.toLowerCase())) {
                    accounts.push({
                        id: accounts.length + 1,
                        fullName: studentName,
                        email: email,
                        branch: branch,
                        cohortYear: "2026",
                        avatar: studentName.substring(0, 2).toUpperCase(),
                        isDemo: false
                    });
                    saveAccountsList(accounts);
                }

                const curProfile = getStudentProfile();
                curProfile.fullName = studentName;
                curProfile.branch = branch;
                saveStudentProfile(curProfile);

                showInstagramToast(`✓ Added & switched to ${studentName}!`);
                closeAllModals();
                setTimeout(() => window.location.reload(), 500);
            } catch (err) {
                if (errDiv) {
                    errDiv.textContent = err.message || "Failed to sign in.";
                    errDiv.style.display = "block";
                }
            } finally {
                submitBtn.disabled = false;
                submitBtn.innerHTML = `<i class="fa-solid fa-arrow-right-to-bracket"></i> Sign In &amp; Add`;
            }
        });
    }

    // Handle Create Account Form Submission
    const createForm = document.getElementById("ig-create-account-form");
    if (createForm) {
        createForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const fullName = document.getElementById("ig-reg-name").value.trim();
            const email = document.getElementById("ig-reg-email").value.trim();
            const password = document.getElementById("ig-reg-password").value;
            const branch = document.getElementById("ig-reg-branch").value;
            const errDiv = document.getElementById("ig-create-error");
            const submitBtn = document.getElementById("ig-create-submit-btn");

            if (!fullName || !email || !password) return;
            if (errDiv) errDiv.style.display = "none";
            submitBtn.disabled = true;
            submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Creating Account...`;

            try {
                const baseUrl = getApiBaseUrl();
                // 1. Register
                const regRes = await fetchWithTimeout(`${baseUrl}/auth/register`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        full_name: fullName,
                        email: email,
                        password: password,
                        academic_branch: branch,
                        cohort_year: 2026
                    })
                }, 4000);

                const regData = await regRes.json();
                if (!regRes.ok) {
                    throw new Error(regData.error || "Registration failed.");
                }

                // 2. Automatically Log In
                const loginRes = await fetchWithTimeout(`${baseUrl}/auth/login`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email, password })
                }, 4000);

                const loginData = await loginRes.json();
                if (!loginRes.ok || !loginData.access_token) {
                    throw new Error("Account created! Please sign in.");
                }

                // 3. Save session
                localStorage.setItem("dron_ai_token", loginData.access_token);
                localStorage.setItem("dron_active_account_email", email);

                // Add to saved accounts
                const accounts = getSavedAccounts();
                const initials = fullName
                    .trim()
                    .split(/\s+/)
                    .map((n) => n[0])
                    .join("")
                    .substring(0, 2)
                    .toUpperCase() || "ST";

                accounts.push({
                    id: accounts.length + 1,
                    fullName: fullName,
                    email: email,
                    branch: branch,
                    cohortYear: "2026",
                    avatar: initials,
                    isDemo: false
                });
                saveAccountsList(accounts);

                const curProfile = getStudentProfile();
                curProfile.fullName = fullName;
                curProfile.branch = branch;
                saveStudentProfile(curProfile);

                showInstagramToast(`✓ Welcome to Dron AI, ${fullName}!`);
                closeAllModals();
                setTimeout(() => window.location.reload(), 500);
            } catch (err) {
                if (errDiv) {
                    errDiv.textContent = err.message || "Failed to create account.";
                    errDiv.style.display = "block";
                }
            } finally {
                submitBtn.disabled = false;
                submitBtn.innerHTML = `<i class="fa-solid fa-user-plus"></i> Create &amp; Sign In`;
            }
        });
    }
}

// Global modal pre-fill helper
window.prefillAddAccount = function(email, password) {
    const emailInput = document.getElementById("ig-add-email");
    const pwdInput = document.getElementById("ig-add-password");
    if (emailInput) emailInput.value = email;
    if (pwdInput) pwdInput.value = password;
};
window.closeAllModals = closeAllModals;


// ═══════════════════════════════════════════════════════════════
// Page 1: Unified Data Input Page Handlers (input.html)
// ═══════════════════════════════════════════════════════════════
function initInputPage() {
    const profile = getStudentProfile();

    // 1. Populate basic inputs (snapping select controls to nearest numeric option if needed)
    const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (!el || val === undefined || val === null) return;
        if (el.tagName === "SELECT" && !Array.from(el.options).some((o) => o.value === String(val))) {
            const target = Number(val);
            if (Number.isFinite(target)) {
                let bestOpt = el.options[0];
                let bestDiff = Infinity;
                Array.from(el.options).forEach((opt) => {
                    const diff = Math.abs(Number(opt.value) - target);
                    if (Number.isFinite(diff) && diff < bestDiff) {
                        bestDiff = diff;
                        bestOpt = opt;
                    }
                });
                if (bestOpt) el.value = bestOpt.value;
                return;
            }
        }
        el.value = val;
    };

    setVal("input-full-name", profile.fullName);
    setVal("input-branch", profile.branch);
    setVal("input-cohort", profile.cohortYear);
    setVal("input-sem", profile.currentSem);
    setVal("input-tenth", profile.tenthPct);
    setVal("input-twelfth", profile.twelfthPct);
    setVal("input-cgpa", profile.cgpa);
    setVal("input-attendance", profile.attendancePct);
    setVal("input-backlogs", profile.activeBacklogs);
    setVal("input-dsa-solved", profile.problemsSolved ?? 240);

    setVal("input-projects", profile.projectsCount);
    setVal("input-internships", profile.internshipsCount);
    setVal("input-certifications", profile.certificationsCount);
    setVal("input-hackathons", profile.hackathonsCount);

    setVal("input-github", profile.githubUrl);
    setVal("input-leetcode", profile.leetcodeUrl);
    setVal("input-codeforces", profile.codeforcesUrl);
    setVal("input-codechef", profile.codechefUrl);
    setVal("input-gfg", profile.gfgUrl);
    setVal("input-kaggle", profile.kaggleUrl);

    // Resume upload preview & state
    const resumeInput = document.getElementById("input-resume");
    const resumeStatus = document.getElementById("resume-file-status");
    let selectedResumeName = profile.resumeName || "";
    if (resumeStatus && selectedResumeName) {
        resumeStatus.textContent = `Uploaded: ${selectedResumeName}`;
    }
    if (resumeInput) {
        resumeInput.addEventListener("change", () => {
            const file = resumeInput.files && resumeInput.files[0];
            if (file) {
                selectedResumeName = file.name;
                if (resumeStatus) {
                    const kb = Math.max(1, Math.round(file.size / 1024));
                    resumeStatus.textContent = `Selected: ${file.name} (${kb} KB)`;
                }
            }
        });
    }

    // 2. Populate and bind Dynamic Tech Stack (Unique Techs + Basic/Advanced/Master)
    const TECH_OPTIONS = [
        "Python",
        "C++",
        "Java",
        "JavaScript / TypeScript",
        "Go",
        "Rust",
        "SQL & Databases",
        "AI / ML Tools (PyTorch / TensorFlow)",
        "GenAI / LangChain",
        "React / Next.js",
        "Docker / Kubernetes",
        "Cloud (AWS / GCP)"
    ];
    const techListContainer = document.getElementById("tech-stack-list");
    const addTechBtn = document.getElementById("btn-add-tech");

    const syncTechOptionAvailability = () => {
        if (!techListContainer) return;
        const selects = Array.from(techListContainer.querySelectorAll(".tech-name-select"));
        const chosenSet = new Set(selects.map((s) => s.value));

        selects.forEach((sel) => {
            Array.from(sel.options).forEach((opt) => {
                opt.disabled = opt.value !== sel.value && chosenSet.has(opt.value);
            });
        });

        if (addTechBtn) {
            const remaining = TECH_OPTIONS.some((t) => !chosenSet.has(t));
            addTechBtn.disabled = !remaining;
        }
    };

    const getNextAvailableTech = () => {
        if (!techListContainer) return TECH_OPTIONS[0];
        const chosenSet = new Set(
            Array.from(techListContainer.querySelectorAll(".tech-name-select")).map((s) => s.value)
        );
        return TECH_OPTIONS.find((t) => !chosenSet.has(t)) || null;
    };

    const createTechRow = (techName = "Python", techLevel = "Basic") => {
        if (!techListContainer) return;
        const chosenSet = new Set(
            Array.from(techListContainer.querySelectorAll(".tech-name-select")).map((s) => s.value)
        );
        const resolvedTech = chosenSet.has(techName) ? getNextAvailableTech() : techName;
        if (!resolvedTech) return;

        const row = document.createElement("div");
        row.className = "tech-stack-row";
        row.style.cssText = "display: grid; grid-template-columns: 1fr 180px auto; gap: 0.75rem; align-items: center;";

        const techSelect = document.createElement("select");
        techSelect.className = "form-control tech-name-select";
        TECH_OPTIONS.forEach((opt) => {
            const optionEl = document.createElement("option");
            optionEl.value = opt;
            optionEl.textContent = opt;
            if (opt === resolvedTech) optionEl.selected = true;
            techSelect.appendChild(optionEl);
        });
        techSelect.addEventListener("change", syncTechOptionAvailability);

        const levelSelect = document.createElement("select");
        levelSelect.className = "form-control tech-level-select";
        ["Basic", "Advanced", "Master"].forEach((lvl) => {
            const optionEl = document.createElement("option");
            optionEl.value = lvl;
            optionEl.textContent = lvl;
            if (lvl === techLevel) optionEl.selected = true;
            levelSelect.appendChild(optionEl);
        });

        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "btn btn-outline btn-small";
        removeBtn.title = "Remove technology";
        removeBtn.innerHTML = '<i class="fa-solid fa-xmark"></i>';
        removeBtn.addEventListener("click", () => {
            row.remove();
            syncTechOptionAvailability();
        });

        row.appendChild(techSelect);
        row.appendChild(levelSelect);
        row.appendChild(removeBtn);
        techListContainer.appendChild(row);
        syncTechOptionAvailability();
    };

    if (techListContainer) {
        techListContainer.innerHTML = "";
        const initialTech = Array.isArray(profile.techStack) && profile.techStack.length > 0
            ? profile.techStack
            : [
                { name: "Python", level: "Advanced" },
                { name: "C++", level: "Basic" },
                { name: "AI / ML Tools (PyTorch / TensorFlow)", level: "Advanced" },
            ];
        initialTech.forEach((item) => createTechRow(item.name, item.level));
    }

    if (addTechBtn) {
        addTechBtn.addEventListener("click", () => {
            const nextTech = getNextAvailableTech();
            if (nextTech) createTechRow(nextTech, "Basic");
        });
    }

    // 3. Populate Soft Skill Selectors
    const soft = profile.softSkills || {};
    setVal("slider-communication", soft.communication);
    setVal("slider-problem-solving", soft.problemSolving);
    setVal("slider-leadership", soft.leadership);
    setVal("slider-adaptability", soft.adaptability);

    // 4. "Load Demo Profile" Helper Button
    const demoBtn = document.getElementById("btn-load-demo");
    if (demoBtn) {
        demoBtn.addEventListener("click", () => {
            saveStudentProfile(DEFAULT_STUDENT_PROFILE);
            window.location.reload();
        });
    }

    // 5. Form Submission
    const form = document.getElementById("student-input-form");
    if (form) {
        form.addEventListener("submit", async (e) => {
            e.preventDefault();

            const submitBtn = form.querySelector("button[type='submit']");
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Running ML Pipeline...';
            }

            // Collect dynamic tech stack rows
            const techRows = document.querySelectorAll("#tech-stack-list .tech-stack-row");
            const techStack = Array.from(techRows).map((row) => ({
                name: row.querySelector(".tech-name-select")?.value || "Python",
                level: row.querySelector(".tech-level-select")?.value || "Basic",
            }));
            const skillsArray = Array.from(new Set(techStack.map((t) => t.name)));

            const parseNum = (id, fallback) => {
                const el = document.getElementById(id);
                if (!el || el.value === undefined || el.value === null || el.value.trim() === "") {
                    return fallback;
                }
                const num = Number(el.value);
                return isNaN(num) ? fallback : num;
            };

            const updatedProfile = {
                ...profile,
                fullName: document.getElementById("input-full-name")?.value || "Rohan Jha",
                branch: document.getElementById("input-branch")?.value || "Computer Science & Engineering",
                cohortYear: document.getElementById("input-cohort")?.value || "2026",
                currentSem: document.getElementById("input-sem")?.value || "Semester 6",
                tenthPct: parseNum("input-tenth", 90.0),
                twelfthPct: parseNum("input-twelfth", 88.0),
                cgpa: parseNum("input-cgpa", 8.5),
                attendancePct: parseNum("input-attendance", 85.0),
                activeBacklogs: Number(document.getElementById("input-backlogs")?.value) || 0,
                problemsSolved: Math.max(0, Math.round(parseNum("input-dsa-solved", 240))),
                techStack,
                technicalSkills: skillsArray,
                softSkills: {
                    communication: Number(document.getElementById("slider-communication")?.value) || 75,
                    problemSolving: Number(document.getElementById("slider-problem-solving")?.value) || 85,
                    leadership: Number(document.getElementById("slider-leadership")?.value) || 75,
                    adaptability: Number(document.getElementById("slider-adaptability")?.value) || 85,
                },
                projectsCount: Number(document.getElementById("input-projects")?.value) || 0,
                internshipsCount: Number(document.getElementById("input-internships")?.value) || 0,
                certificationsCount: Number(document.getElementById("input-certifications")?.value) || 0,
                hackathonsCount: Number(document.getElementById("input-hackathons")?.value) || 0,
                githubUrl: document.getElementById("input-github")?.value || "",
                leetcodeUrl: document.getElementById("input-leetcode")?.value || "",
                codeforcesUrl: document.getElementById("input-codeforces")?.value || "",
                codechefUrl: document.getElementById("input-codechef")?.value || "",
                gfgUrl: document.getElementById("input-gfg")?.value || "",
                kaggleUrl: document.getElementById("input-kaggle")?.value || "",
                resumeName: selectedResumeName || "",
            };

            saveStudentProfile(updatedProfile);

            // Synchronize student data to backend DB and trigger ML inference
            try {
                await syncProfileToBackend(updatedProfile);
                await Promise.allSettled([
                    apiCall("/predictions/placement", "POST"),
                    apiCall("/career/recommend", "POST", { top_k: 5 }),
                    apiCall("/metrics/sync-platforms", "POST", {
                        github_handle: updatedProfile.githubUrl,
                        leetcode_username: updatedProfile.leetcodeUrl,
                        codeforces_handle: updatedProfile.codeforcesUrl,
                        codechef_handle: updatedProfile.codechefUrl,
                        geeksforgeeks_handle: updatedProfile.gfgUrl,
                        kaggle_handle: updatedProfile.kaggleUrl,
                    }),
                ]);
            } catch (err) {
                console.warn("Backend ML sync notification:", err);
            }

            // Redirect to Mentorship Dashboard
            window.location.href = "dashboard.html";
        });
    }
}

// ═══════════════════════════════════════════════════════════════
// Page 2: Main Mentorship Dashboard Handlers (dashboard.html)
// ═══════════════════════════════════════════════════════════════
async function initDashboardPage() {
    const profile = getStudentProfile();

    // 1. Populate KPI Ribbon
    const setText = (id, text) => {
        const el = document.getElementById(id);
        if (el) el.textContent = text;
    };

    setText("kpi-cgpa-val", Number(profile.cgpa).toFixed(2));
    setText("kpi-attendance-val", `${Number(profile.attendancePct).toFixed(1)}%`);
    setText("kpi-backlogs-val", `${profile.activeBacklogs} Active`);

    // Populate Profile & Data Provenance Strip
    const compEl = document.getElementById("dash-profile-completion");
    if (compEl) {
        const hasCore = Boolean(profile.fullName && profile.cgpa !== undefined);
        const hasTech = Array.isArray(profile.techStack) ? profile.techStack.length > 0 : Boolean((profile.technicalSkills || []).length);
        const hasTel = Boolean(profile.githubUrl || profile.leetcodeUrl);
        const pct = (hasCore ? 45 : 0) + (hasTech ? 25 : 0) + (hasTel ? 20 : 0) + (profile.careerPreferences?.domains?.length ? 10 : 0);
        compEl.textContent = `${Math.min(100, pct)}%`;
    }
    const telEl = document.getElementById("dash-telemetry-status");
    if (telEl) {
        const gh = profile.githubUrl ? "GitHub Linked" : "GitHub Unlinked";
        const lc = profile.leetcodeUrl ? "LeetCode Linked" : "LeetCode Unlinked";
        telEl.textContent = `${gh} • ${lc}`;
    }
    const assEl = document.getElementById("dash-assessment-status");
    if (assEl) {
        const vals = Object.values(profile.assessments || {});
        const done = vals.filter((a) => a.status === "Completed").length;
        const skipped = vals.filter((a) => a.status === "Skipped").length;
        assEl.textContent = vals.length ? `${done} Completed, ${skipped} Skipped (Optional)` : "Optional (Not Started)";
    }
    const updEl = document.getElementById("dash-profile-updated");
    if (updEl && profile.profileUpdatedAt) {
        updEl.textContent = `Updated: ${new Date(profile.profileUpdatedAt).toLocaleDateString()}`;
    }
    setText("kpi-solved-val", `${profile.problemsSolved || 240}+`);
    setText("kpi-commits-val", `${profile.totalCommits || 180}+`);

    // Baseline heuristic values (fallback if backend is offline)
    let readinessScore = calculatePlacementReadiness(profile);
    let careerMatches = calculateCareerMatches(profile);

    // 2. Render Card 1: Academic Trajectory Line Chart immediately (profile-only, no backend wait)
    renderAcademicTrajectoryChart(profile);

    // 3. Fetch Live ML Predictions from XGBoost & Cosine Recommender
    try {
        const [mlPred, mlCareer] = await Promise.allSettled([
            apiCall("/predictions/placement", "POST"),
            apiCall("/career/recommend", "POST", { top_k: 5 }),
        ]);

        if (mlPred.status === "fulfilled" && mlPred.value && typeof mlPred.value.placement_probability === "number") {
            readinessScore = Math.round(mlPred.value.placement_probability * 100);

            // Update badge with live ML tier
            const tierBadge = document.querySelector(".dash-card-header .badge");
            if (tierBadge && mlPred.value.readiness_tier) {
                tierBadge.textContent = `XGBoost: ${mlPred.value.readiness_tier}`;
            }
        }

        if (mlCareer.status === "fulfilled" && mlCareer.value && Array.isArray(mlCareer.value.recommendations) && mlCareer.value.recommendations.length > 0) {
            careerMatches = mlCareer.value.recommendations.map((rec, idx) => ({
                role: rec.career,
                matchPct: Math.round(rec.match_pct),
                tag: idx === 0 ? "Top Match" : idx === 1 ? "Strong Fit" : "Viable Pathway",
                rankClass: idx === 0 ? "rank-1" : idx === 1 ? "rank-2" : "rank-3",
                fillClass: idx === 0 ? "fill-cyan" : idx === 1 ? "fill-purple" : "fill-slate",
                description: rec.description || "Calculated using Cosine Vector Proximity against industry benchmarks.",
            }));

            // Update Top Recommended Role in KPI ribbon
            const topRoleEl = document.querySelector(".kpi-card:nth-child(4) .kpi-value");
            if (topRoleEl && careerMatches[0]) {
                topRoleEl.textContent = careerMatches[0].role;
            }
            const skillsMatchEl = document.getElementById("kpi-skills-match-val");
            if (skillsMatchEl && careerMatches[0]) {
                skillsMatchEl.textContent = `${careerMatches[0].matchPct}% Match`;
            }
        }
    } catch (err) {
        console.warn("Could not retrieve live ML predictions, using fallback:", err);
    }

    // 4. Render Card 2: Placement Readiness Semi-Circle Donut Gauge (Chart.js)
    renderPlacementGaugeChart(readinessScore);

    // 5. Render Card 3: Career Direction Top Matches
    renderCareerDirectionList(careerMatches);
}

/**
 * Render Chart.js line chart comparing historical semester CGPAs with predicted trend.
 */
function renderAcademicTrajectoryChart(profile) {
    const ctx = document.getElementById("academicTrajectoryChart");
    if (!ctx || typeof Chart === "undefined") return;

    const hist = profile.historicalSemesters || [8.10, 8.35, 8.50, 8.90, 8.65];
    const predicted = profile.predictedNextCgpa || 8.85;

    // Dual series: historical and dotted projection
    const labels = ["Sem 1", "Sem 2", "Sem 3", "Sem 4", "Sem 5", "Sem 6 (Est)", "Sem 7 (Est)"];
    const historicalData = [...hist, null, null];
    const projectionData = [null, null, null, null, hist[hist.length - 1], predicted, Number((predicted + 0.1).toFixed(2))];

    new Chart(ctx, {
        type: "line",
        data: {
            labels: labels,
            datasets: [
                {
                    label: "Historical CGPA",
                    data: historicalData,
                    borderColor: "#22C55E",
                    backgroundColor: (context) => {
                        const chart = context.chart;
                        const { ctx, chartArea } = chart;
                        if (!chartArea) return "rgba(134, 239, 172, 0.1)";
                        const gradient = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
                        gradient.addColorStop(0, "rgba(134, 239, 172, 0.25)");
                        gradient.addColorStop(1, "rgba(134, 239, 172, 0.0)");
                        return gradient;
                    },
                    borderWidth: 3,
                    fill: true,
                    tension: 0.35,
                    pointBackgroundColor: "#22C55E",
                    pointBorderColor: "#FFFFFF",
                    pointBorderWidth: 2,
                    pointRadius: 5,
                    pointHoverRadius: 7,
                },
                {
                    label: "AI Projected Trajectory",
                    data: projectionData,
                    borderColor: "#64748B",
                    borderDash: [6, 4],
                    borderWidth: 2.5,
                    fill: false,
                    tension: 0.35,
                    pointBackgroundColor: "#64748B",
                    pointBorderColor: "#FFFFFF",
                    pointBorderWidth: 2,
                    pointRadius: 5,
                    pointHoverRadius: 7,
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                intersect: false,
                mode: "index",
            },
            plugins: {
                legend: {
                    display: true,
                    position: "top",
                    align: "end",
                    labels: {
                        color: "#334155",
                        font: { size: 11, family: "'Inter', sans-serif", weight: "600" },
                        boxWidth: 12,
                        usePointStyle: true,
                    }
                },
                tooltip: {
                    backgroundColor: "#FFFFFF",
                    titleColor: "#111827",
                    bodyColor: "#16A34A",
                    borderColor: "#E5E7EB",
                    borderWidth: 1,
                    padding: 10,
                    boxPadding: 4,
                }
            },
            scales: {
                y: {
                    min: 7.0,
                    max: 10.0,
                    grid: {
                        color: "#E5E7EB",
                    },
                    ticks: {
                        color: "#64748b",
                        font: { family: "'JetBrains Mono', monospace", size: 11 },
                        stepSize: 0.5,
                    }
                },
                x: {
                    grid: {
                        display: false,
                    },
                    ticks: {
                        color: "#64748B",
                        font: { size: 11, weight: "500" },
                    }
                }
            }
        }
    });
}

/**
 * Render Chart.js semi-circle gauge donut chart for placement readiness score.
 */
function renderPlacementGaugeChart(readinessScore) {
    const ctx = document.getElementById("placementGaugeChart");
    if (!ctx || typeof Chart === "undefined") return;

    const remaining = Math.max(0, 100 - readinessScore);

    new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: ["Readiness Index", "Remediation Deficit"],
            datasets: [
                {
                    data: [readinessScore, remaining],
                    backgroundColor: [
                        "#22C55E",
                        "#E2E8F0"
                    ],
                    hoverBackgroundColor: [
                        "#16A34A",
                        "#E2E8F0"
                    ],
                    borderWidth: 0,
                    borderRadius: [10, 0],
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            circumference: 180,
            rotation: 270,
            cutout: "82%",
            plugins: {
                legend: { display: false },
                tooltip: { enabled: false }
            }
        }
    });

    const percentText = document.getElementById("gauge-readout-percent");
    if (percentText) {
        percentText.textContent = `${readinessScore}%`;
    }
}

/**
 * Render dynamic list of top career matches.
 */
function renderCareerDirectionList(matches) {
    const container = document.getElementById("career-matches-container");
    if (!container || !Array.isArray(matches)) return;

    container.replaceChildren();

    matches.slice(0, 3).forEach((match, idx) => {
        const card = document.createElement("div");
        card.className = "career-item-card";

        const header = document.createElement("div");
        header.className = "career-item-header";

        const titleWrap = document.createElement("div");
        titleWrap.className = "career-title-wrap";

        const rankPill = document.createElement("span");
        rankPill.className = `career-rank-pill ${match.rankClass || ""}`.trim();
        rankPill.textContent = `#${idx + 1}`;

        const nameSpan = document.createElement("span");
        nameSpan.className = "career-name";
        nameSpan.textContent = match.role || "";

        titleWrap.appendChild(rankPill);
        titleWrap.appendChild(nameSpan);

        const scorePill = document.createElement("span");
        scorePill.className = "career-score-pill";
        scorePill.textContent = `${match.matchPct}% Match`;

        header.appendChild(titleWrap);
        header.appendChild(scorePill);

        const progressBg = document.createElement("div");
        progressBg.className = "career-progress-bar-bg";

        const progressFill = document.createElement("div");
        progressFill.className = `career-progress-fill ${match.fillClass || ""}`.trim();
        progressFill.style.width = `${match.matchPct}%`;

        progressBg.appendChild(progressFill);

        card.appendChild(header);
        card.appendChild(progressBg);

        container.appendChild(card);
    });
}

// ═══════════════════════════════════════════════════════════════
// Deep Dive Sub-Pages Handlers (academic.html, placement.html, career.html, roadmap.html)
// ═══════════════════════════════════════════════════════════════

/**
 * Page: academic.html (Detailed regression forecast & backlog risk)
 */
function initAcademicPage() {
    const profile = getStudentProfile();
    const ctx = document.getElementById("academicRegressionChart");
    if (ctx && typeof Chart !== "undefined") {
        new Chart(ctx, {
            type: "line",
            data: {
                labels: ["Sem 1", "Sem 2", "Sem 3", "Sem 4", "Sem 5", "Sem 6 (Predicted)", "Sem 7 (Predicted)", "Sem 8 (Predicted)"],
                datasets: [
                    {
                        label: "Academic Performance",
                        data: [8.10, 8.35, 8.50, 8.90, 8.65, 8.85, 8.95, 9.05],
                        borderColor: "#22C55E",
                        backgroundColor: "rgba(134, 239, 172, 0.2)",
                        fill: true,
                        tension: 0.3,
                        pointRadius: 5,
                    },
                    {
                        label: "University Cohort Benchmark (CSE)",
                        data: [7.80, 7.90, 8.00, 8.10, 8.15, 8.20, 8.25, 8.30],
                        borderColor: "#94A3B8",
                        borderDash: [5, 5],
                        borderWidth: 2,
                        fill: false,
                        pointRadius: 0,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { labels: { color: "#111827" } }
                },
                scales: {
                    y: { min: 7.0, max: 10.0, grid: { color: "#E5E7EB" }, ticks: { color: "#64748B" } },
                    x: { grid: { display: false }, ticks: { color: "#111827" } }
                }
            }
        });
    }
}

/**
 * Page: placement.html (Classification factors & interview competency)
 */
async function initPlacementPage() {
    let factorLabels = ["Academic CGPA", "Algorithmic DSA", "Python / Core Tech", "Projects Portfolio", "Internships", "Communication"];
    let factorWeights = [28, 24, 18, 14, 10, 6];
    let readinessScore = 74;

    const FEATURE_PRETTY_NAMES = {
        cgpa: "Academic CGPA",
        attendance_pct: "Academic Attendance",
        active_backlogs: "Active Backlogs",
        dsa_score: "Algorithmic DSA",
        python_prof: "Python Proficiency",
        cpp_prof: "C++ Proficiency",
        aiml_knowledge: "AI/ML Modeling",
        total_commits: "GitHub Activity",
        problems_solved: "LeetCode Solved",
        contest_rating: "Contest Rating",
        project_count: "Projects Portfolio",
        communication_score: "Communication & Soft Skills",
        internship_exp: "Internship Experience"
    };

    try {
        const mlPred = await apiCall("/predictions/placement", "POST");
        if (mlPred && typeof mlPred.placement_probability === "number") {
            readinessScore = Math.round(mlPred.placement_probability * 100);

            const scoreBanner = document.querySelector(".page-intro-banner .badge-success");
            if (scoreBanner) {
                scoreBanner.replaceChildren();
                const icon = document.createElement("i");
                icon.className = "fa-solid fa-shield-halved";
                scoreBanner.appendChild(icon);
                const tier = mlPred.readiness_tier || "Assessment Pending";
                scoreBanner.appendChild(document.createTextNode(` Overall Score: ${readinessScore}% (${tier})`));
            }

            if (mlPred.feature_importance && typeof mlPred.feature_importance === "object") {
                const sorted = Object.entries(mlPred.feature_importance)
                    .map(([k, v]) => ({ key: k, label: FEATURE_PRETTY_NAMES[k] || k, weight: Math.round(v * 100) }))
                    .sort((a, b) => b.weight - a.weight)
                    .slice(0, 6);

                if (sorted.length > 0) {
                    factorLabels = sorted.map(s => s.label);
                    factorWeights = sorted.map(s => s.weight);
                }
            }
        }
    } catch (e) {
        console.warn("Could not load ML placement factors:", e);
    }

    const ctx = document.getElementById("placementFactorsChart");
    if (ctx && typeof Chart !== "undefined") {
        new Chart(ctx, {
            type: "bar",
            data: {
                labels: factorLabels,
                datasets: [{
                    label: "XGBoost Model Feature Impact Weight (%)",
                    data: factorWeights,
                    backgroundColor: [
                        "#22C55E",
                        "#4ADE80",
                        "#86EFAC",
                        "#A7F3D0",
                        "#BBF7D0",
                        "#DCFCE7"
                    ],
                    borderRadius: 6,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: "y",
                plugins: {
                    legend: { display: false },
                },
                scales: {
                    x: { max: Math.max(...factorWeights, 35) + 5, grid: { color: "#E5E7EB" }, ticks: { color: "#64748B" } },
                    y: { grid: { display: false }, ticks: { color: "#111827" } }
                }
            }
        });
    }
}

/**
 * Page: career.html (Radar Comparison: Current vs Role Requirements)
 */
async function initCareerPage() {
    const profile = getStudentProfile();
    const topBadge = document.getElementById("top-career-match-badge");

    try {
        const mlCareer = await apiCall("/career/recommend", "POST", { top_k: 5 });
        if (mlCareer && Array.isArray(mlCareer.recommendations) && mlCareer.recommendations.length > 0) {
            const top = mlCareer.recommendations[0];
            if (topBadge) {
                topBadge.textContent = `#1 Match: ${top.career} (${Math.round(top.match_pct)}%)`;
            }

            const tableBody = document.querySelector(".data-table tbody");
            if (tableBody) {
                tableBody.replaceChildren();
                mlCareer.recommendations.slice(0, 5).forEach((rec, idx) => {
                    const tr = document.createElement("tr");
                    const rankClass = idx === 0 ? "rank-1" : idx === 1 ? "rank-2" : "rank-3";

                    const tdRank = document.createElement("td");
                    const rankSpan = document.createElement("span");
                    rankSpan.className = `career-rank-pill ${rankClass}`;
                    rankSpan.textContent = `#${idx + 1}`;
                    tdRank.appendChild(rankSpan);

                    const tdRole = document.createElement("td");
                    const strongRole = document.createElement("strong");
                    strongRole.textContent = rec.career || "";
                    tdRole.appendChild(strongRole);

                    const tdMatch = document.createElement("td");
                    const matchSpan = document.createElement("span");
                    matchSpan.style.fontFamily = "var(--font-mono)";
                    matchSpan.style.color = "#16A34A";
                    matchSpan.style.fontWeight = "700";
                    matchSpan.textContent = `${Math.round(rec.match_pct)}% Match`;
                    tdMatch.appendChild(matchSpan);

                    const tdDesc = document.createElement("td");
                    const descBadge = document.createElement("span");
                    descBadge.className = `badge ${idx === 0 ? "badge-success" : "badge-neutral"}`;
                    descBadge.textContent = rec.description || "Target Pathway";
                    tdDesc.appendChild(descBadge);

                    tr.replaceChildren(tdRank, tdRole, tdMatch, tdDesc);
                    tableBody.appendChild(tr);
                });
            }
        }
    } catch (e) {
        console.warn("Could not load ML career recommendations:", e);
    }

    const ctx = document.getElementById("careerRadarChart");
    if (ctx && typeof Chart !== "undefined") {
        const skillsList = Array.isArray(profile.technicalSkills) ? profile.technicalSkills : [];
        const studentScores = [
            skillsList.includes("DSA") ? 85 : 45,
            skillsList.includes("Python") ? 90 : 40,
            skillsList.includes("C/C++") ? 80 : 35,
            skillsList.includes("AI/ML") ? 85 : 30,
            skillsList.includes("SQL") ? 80 : 35,
            Number(profile.softSkills?.communication) || 75
        ];

        new Chart(ctx, {
            type: "radar",
            data: {
                labels: ["DSA Mastery", "Python & Scripting", "System Architecture", "AI/ML Modeling", "SQL & Pipelines", "Soft Skills"],
                datasets: [
                    {
                        label: "Current Student Profile",
                        data: studentScores,
                        borderColor: "#22C55E",
                        backgroundColor: "rgba(134, 239, 172, 0.25)",
                        pointBackgroundColor: "#22C55E",
                        borderWidth: 2,
                    },
                    {
                        label: "Ideal Target (Data / ML Engineer)",
                        data: [85, 90, 80, 85, 85, 80],
                        borderColor: "#0284C7",
                        backgroundColor: "rgba(2, 132, 199, 0.12)",
                        pointBackgroundColor: "#0284C7",
                        borderDash: [4, 4],
                        borderWidth: 2,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { labels: { color: "#111827" } }
                },
                scales: {
                    r: {
                        angleLines: { color: "#E5E7EB" },
                        grid: { color: "#E5E7EB" },
                        pointLabels: { color: "#111827", font: { size: 11 } },
                        ticks: { display: false, min: 0, max: 100 }
                    }
                }
            }
        });
    }
}

/**
 * Page: roadmap.html (Interactive Skill-Gap Task Checklist)
 */
function initRoadmapPage() {
    const checkboxes = document.querySelectorAll(".roadmap-task-check");
    const progressFill = document.getElementById("roadmap-progress-fill");
    const progressText = document.getElementById("roadmap-progress-percent");

    const updateRoadmapProgress = () => {
        const total = checkboxes.length;
        if (total === 0) return;
        let checked = 0;
        checkboxes.forEach((cb) => {
            if (cb.checked) checked++;
        });

        const pct = Math.round((checked / total) * 100);
        if (progressFill) progressFill.style.width = `${pct}%`;
        if (progressText) progressText.textContent = `${pct}% Complete (${checked}/${total} Tasks)`;
    };

    checkboxes.forEach((cb) => {
        cb.addEventListener("change", () => {
            const item = cb.closest(".roadmap-item");
            if (item) {
                if (cb.checked) item.classList.add("completed");
                else item.classList.remove("completed");
            }
            updateRoadmapProgress();
        });
    });

    updateRoadmapProgress();
}



// ═══════════════════════════════════════════════════════════════
// Main Landing Dashboard Controller (Black & Gold Theme)
// ═══════════════════════════════════════════════════════════════
function initLandingDashboard() {
    // 1. Dynamic Rotating & Fading Subtitles
    const dynamicTarget = document.getElementById("dynamic-subtitle-target");
    if (dynamicTarget) {
        const phrases = [
            "actionable intelligence.",
            "predictive career trajectories.",
            "quantitative placement probabilities.",
            "sequenced milestone roadmaps.",
            "deep academic forecasts."
        ];
        let phraseIdx = 0;
        setInterval(() => {
            dynamicTarget.style.opacity = "0";
            dynamicTarget.style.transform = "translateY(8px)";
            setTimeout(() => {
                phraseIdx = (phraseIdx + 1) % phrases.length;
                dynamicTarget.textContent = phrases[phraseIdx];
                dynamicTarget.style.opacity = "1";
                dynamicTarget.style.transform = "translateY(0)";
            }, 450);
        }, 3600);
    }


    // 3. Header Scrolled Glass Effect
    const header = document.getElementById("landing-header");
    if (header) {
        window.addEventListener("scroll", () => {
            if (window.scrollY > 30) {
                header.classList.add("scrolled");
            } else {
                header.classList.remove("scrolled");
            }
        }, { passive: true });
    }
}

// ═══════════════════════════════════════════════════════════════
// Real-Time Backend & ML Inference Engine Status Monitor
// ═══════════════════════════════════════════════════════════════

function getHealthEndpointUrl() {
    if (typeof API_BASE_URL !== "undefined" && API_BASE_URL) {
        return `${API_BASE_URL}/health`;
    }
    if (window.API_BASE_URL) {
        return `${window.API_BASE_URL}/health`;
    }
    const isLocalStatic = window.location.port === "8000" || window.location.port === "5500" || window.location.port === "3000";
    if (!isLocalStatic && window.location.origin && window.location.origin.startsWith("http")) {
        return "/api/health";
    }
    const host = window.location.hostname || "localhost";
    return `http://${host}:5000/api/health`;
}

async function checkSystemHealth() {
    const pill = document.getElementById("system-status-pill");
    const text = document.getElementById("system-status-text");

    if (!pill || !text) return;

    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 2500);

        const healthUrl = getHealthEndpointUrl();
        const response = await fetch(healthUrl, {
            method: "GET",
            headers: { Accept: "application/json" },
            signal: controller.signal,
        });
        clearTimeout(timeoutId);

        let data = null;
        if (response.ok || response.status === 503) {
            try {
                data = await response.json();
            } catch (jsonErr) {
                setSystemOffline(pill, text, `HTTP ${response.status}: Service Unavailable`);
                return;
            }
        } else {
            setSystemOffline(pill, text, `HTTP ${response.status}: Service Unavailable`);
            return;
        }

        // System is ONLINE only when backend is running AND ML models are fully active
        const isOnline = Boolean(
            data &&
            data.status === "online" &&
            data.models_active === true &&
            data.models &&
            data.models.placement_model === true &&
            data.models.career_recommender === true
        );

        if (isOnline) {
            setSystemOnline(pill, text);
        } else {
            let reason = "ML Engine not activated";
            if (data && data.models) {
                if (!data.models.placement_model && !data.models.career_recommender) {
                    reason = "Placement & Career models offline";
                } else if (!data.models.placement_model) {
                    reason = "Placement XGBoost model offline";
                } else if (!data.models.career_recommender) {
                    reason = "Career Recommender offline";
                }
            } else if (response.status === 503) {
                reason = "ML Inference Service Unavailable";
            }
            setSystemOffline(pill, text, reason);
        }
    } catch (err) {
        setSystemOffline(pill, text, "Backend API offline (connection refused)");
    }
}

function setSystemOnline(pill, text) {
    pill.classList.remove("offline", "checking");
    pill.classList.add("online");
    text.textContent = "SYSTEM ONLINE";
    pill.title = "Backend & ML Inference Engine Live (XGBoost + Cosine Recommender Ready)";
}

function setSystemOffline(pill, text, reason = "Backend or ML models offline") {
    pill.classList.remove("online", "checking");
    pill.classList.add("offline");
    text.textContent = "SYSTEM OFFLINE";
    pill.title = `System Offline: ${reason}`;
}

function initSystemStatusMonitor() {
    const pill = document.getElementById("system-status-pill");
    if (!pill) return;

    // Check immediately upon initial page render
    checkSystemHealth();

    // Poll every 5 seconds for real-time status updates
    setInterval(checkSystemHealth, 5000);
}

// ═══════════════════════════════════════════════════════════════
// Master DOMContentLoaded Dispatcher
// ═══════════════════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", () => {
    const profile = getStudentProfile();
    hydrateCommonUI(profile);
    initSystemStatusMonitor();

    // Identify active view based on elements or pathname
    if (document.querySelector(".landing-hero-section") || document.querySelector(".hero-quote-text")) {
        initLandingDashboard();
    }

    if (document.getElementById("student-input-form") && !document.querySelector('script[src*="profile_intake.js"]')) {
        initInputPage();
    } else if (document.getElementById("academicTrajectoryChart")) {
        initDashboardPage();
    }

    if (document.getElementById("academicRegressionChart")) {
        initAcademicPage();
    }

    if (document.getElementById("placementFactorsChart")) {
        initPlacementPage();
    }

    if (document.getElementById("careerRadarChart")) {
        initCareerPage();
    }

    if (document.querySelector(".roadmap-task-check")) {
        initRoadmapPage();
    }
});
