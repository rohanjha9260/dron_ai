# API Documentation (`/api/v1`)

- **Health**: `GET /api/v1/health`, `GET /api/v1/health/ml`
- **Auth**: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `GET /api/v1/auth/github/login`, `GET /api/v1/auth/github/callback`
- **Users & Skills**: `GET/PUT /api/v1/users/me/profile`, `GET/PUT /api/v1/users/me/skills`
- **Academics**: `GET /api/v1/academics`, `PUT /api/v1/academics/semesters/{semester}`, `POST /api/v1/academics/predict`
- **Metrics & Integrations**: `POST /api/v1/metrics/sync`, `POST /api/v1/metrics/sync/async`, `GET /api/v1/metrics/tasks/{task_id}`, `GET /api/v1/metrics/telemetry`, `GET /api/v1/integrations/status`, `POST /api/v1/integrations/github`, `POST /api/v1/integrations/leetcode`
- **Predictions, Career & Roadmaps**: `POST /api/v1/predictions/placement`, `GET /api/v1/predictions`, `GET /api/v1/career/paths`, `POST /api/v1/career/recommend`, `POST /api/v1/roadmaps/generate`, `GET /api/v1/roadmaps`, `PATCH /api/v1/roadmaps/{id}/tasks/{task_id}`
- **Interviews**: `POST/GET /api/v1/interviews`, `POST /api/v1/interviews/{id}/responses`
