"use client";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: unknown;

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getCookieValue(name: string): string | null {
  if (typeof document === "undefined") return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
  retryOnUnauthorized = true
): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && typeof init.body === "string") {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCookieValue("dron_csrf_token");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  const isAuthTransition = [
    "/auth/login",
    "/auth/register",
    "/auth/refresh",
    "/auth/logout",
  ].includes(path);
  if (res.status === 401 && retryOnUnauthorized && !isAuthTransition) {
    const csrf = getCookieValue("dron_csrf_token");
    const refreshRes = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: csrf ? { "X-CSRF-Token": csrf } : undefined,
    });
    if (refreshRes.ok) {
      return requestJson<T>(path, init, false);
    }
  }

  const text = await res.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = { message: text };
    }
  }

  if (!res.ok) {
    const errObj = parsed.error as Record<string, unknown> | undefined;
    const message =
      (typeof errObj?.message === "string" && errObj.message) ||
      (typeof parsed.message === "string" && parsed.message) ||
      (typeof parsed.detail === "string" && parsed.detail) ||
      `Request failed (${res.status})`;
    const code = typeof errObj?.code === "string" ? errObj.code : undefined;
    throw new ApiError(message, res.status, code, errObj?.details ?? parsed);
  }

  return parsed as T;
}

export interface UserProfileSummary {
  full_name: string;
  cohort_year: number | null;
  academic_branch: string | null;
  target_career_slug: string | null;
  bio: string | null;
}

export interface AuthUser {
  id: string;
  email: string;
  college_id: string | null;
  is_active: boolean;
  is_verified: boolean;
  is_guest: boolean;
  roles: string[];
  profile: UserProfileSummary | null;
}

export interface AcademicRecordItem {
  id: string;
  semester: number;
  cgpa: number;
  attendance_pct: number;
  active_backlogs: number;
}

export interface SkillAssessmentPayload {
  dsa_score: number;
  python_prof: number;
  cpp_prof: number;
  aiml_knowledge: number;
  total_commits: number;
  problems_solved: number;
  contest_rating: number;
  project_count: number;
  communication_score: number;
  internship_exp: number;
}

export interface PlacementPredictionResult {
  prediction_id: string;
  placement_probability: number;
  is_placed: boolean;
  readiness_tier: string;
  feature_importance: Record<string, number>;
  top_factors: string[];
  shap_values?: Record<string, number>;
  base_value?: number | null;
  top_drivers?: Array<{ feature: string; shap_value: number; impact?: string }>;
  created_at?: string;
}

export interface CareerMatchItem {
  career_name: string;
  slug: string;
  match_pct: number;
  gaps?: Record<string, { current: number; required: number; gap: number }>;
}

export interface RoadmapTaskItem {
  id: string;
  roadmap_id?: string;
  phase_number: number;
  phase_title?: string;
  title: string;
  description: string | null;
  skill_key?: string | null;
  priority: string;
  is_completed: boolean;
}

export interface RoadmapItem {
  id: string;
  target_career_path: string;
  total_phases?: number;
  phases_json?: Array<Record<string, unknown>> | Record<string, unknown> | null;
  is_active: boolean;
  tasks: RoadmapTaskItem[];
}

export interface TelemetryResponse {
  success: boolean;
  github_handle: string | null;
  leetcode_username: string | null;
  github_status: string;
  leetcode_status: string;
  last_synced_at: string | null;
  dsa_score: number;
  github?: {
    status: string;
    total_commits: number;
    public_repos: number;
    github_stars: number;
    last_error?: string | null;
  } | null;
  leetcode?: {
    status: string;
    problems_solved: number;
    easy_solved: number;
    medium_solved: number;
    hard_solved: number;
    contest_rating: number;
    last_error?: string | null;
  } | null;
}

export const api = {
  health: () => requestJson<{ status: string; environment?: string }>("/health"),
  mlHealth: () => requestJson<{ status: string; models?: Record<string, unknown> }>("/health/ml"),
  me: () => requestJson<{ user: AuthUser }>("/auth/me"),
  login: (email: string, password: string) =>
    requestJson<{ user: AuthUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    cohort_year?: number;
    academic_branch?: string;
  }) =>
    requestJson<{ user: AuthUser }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => requestJson<{ success: boolean }>("/auth/logout", { method: "POST" }),
  getProfile: () =>
    requestJson<{
      user: AuthUser;
      academics: AcademicRecordItem[];
      skills: SkillAssessmentPayload | null;
    }>("/users/me/profile"),
  updateProfile: (payload: Record<string, unknown>) =>
    requestJson<{ user: AuthUser }>("/users/me/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getSkills: () => requestJson<SkillAssessmentPayload>("/users/me/skills"),
  updateSkills: (payload: Partial<SkillAssessmentPayload>) =>
    requestJson<SkillAssessmentPayload>("/users/me/skills", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getAcademics: () =>
    requestJson<{
      records: AcademicRecordItem[];
    }>("/academics"),
  upsertAcademics: (
    records: Array<{
      semester: number;
      cgpa: number;
      attendance_pct: number;
      active_backlogs: number;
    }>
  ) =>
    requestJson<{ records: AcademicRecordItem[] }>("/academics", {
      method: "PUT",
      body: JSON.stringify({ records }),
    }),
  forecastAcademics: (payload: { attendance_pct: number; study_hours_per_week: number }) =>
    requestJson<{ predicted_cgpa_4_scale: number; predicted_cgpa_10_scale: number }>(
      "/academics/predict",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  predictPlacement: (includeShap = true) =>
    requestJson<PlacementPredictionResult>(
      `/predictions/placement?include_shap=${includeShap ? "true" : "false"}`,
      { method: "POST" }
    ),
  getPredictions: () =>
    requestJson<{ total: number; items: Array<{ id: string; placement_probability: number; readiness_tier: string; created_at: string }> }>(
      "/predictions"
    ),
  recommendCareers: (topK = 5) =>
    requestJson<{ recommendations: CareerMatchItem[] }>("/career/recommend", {
      method: "POST",
      body: JSON.stringify({ top_k: topK }),
    }),
  listCareerPaths: () =>
    requestJson<{ paths: Array<{ slug: string; name: string; description?: string }> }>(
      "/career/paths"
    ),
  generateRoadmap: (targetCareer: string, maxPhases = 4) =>
    requestJson<{ success: boolean; roadmap: RoadmapItem }>("/roadmaps/generate", {
      method: "POST",
      body: JSON.stringify({ target_career: targetCareer, max_phases: maxPhases }),
    }),
  listRoadmaps: () => requestJson<{ success: boolean; roadmaps: RoadmapItem[] }>("/roadmaps"),
  updateRoadmapTask: (roadmapId: string, taskId: string, isCompleted: boolean) =>
    requestJson<{ success: boolean; task: RoadmapTaskItem }>(
      `/roadmaps/${roadmapId}/tasks/${taskId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ is_completed: isCompleted }),
      }
    ),
  getTelemetry: () => requestJson<TelemetryResponse>("/metrics/telemetry"),
  syncMetrics: (payload: { github_handle?: string; leetcode_username?: string }) =>
    requestJson<TelemetryResponse>("/metrics/sync", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  syncMetricsAsync: (payload: { github_handle?: string; leetcode_username?: string }) =>
    requestJson<{ task_id: string; status: string; mode: string; result?: TelemetryResponse }>(
      "/metrics/sync/async",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  getMetricsTaskStatus: (taskId: string) =>
    requestJson<{
      task_id: string;
      status: string;
      mode: string;
      result?: TelemetryResponse;
      error?: string;
    }>(`/metrics/tasks/${taskId}`),
  listInterviews: () =>
    requestJson<{
      items: Array<{
        id: string;
        role_slug: string;
        status: string;
        overall_score: number | null;
        created_at: string;
      }>;
    }>("/interviews"),
  startInterview: (roleSlug: string) =>
    requestJson<{
      id: string;
      role_slug: string;
      status: string;
      questions: Array<{ code: string; prompt: string; focus: string }>;
    }>("/interviews", {
      method: "POST",
      body: JSON.stringify({ role_slug: roleSlug }),
    }),
  submitInterviewResponse: (sessionId: string, questionCode: string, answerText: string) =>
    requestJson<{
      response: { score: number; feedback: string };
      session: { id: string; status: string; overall_score: number | null };
    }>(`/interviews/${sessionId}/responses`, {
      method: "POST",
      body: JSON.stringify({ question_code: questionCode, answer_text: answerText }),
    }),
};
