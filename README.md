# Brototype AI Interviewer Evaluator

Evaluates **the interviewer** (not the candidate) in recorded technical interviews: transcript with timestamps, speaker roles, a 100-point rubric score, and evidence for every score. Includes a management dashboard and PDF/Excel reports.

## How it works (privacy by design)

1. Upload a video (or paste a Brototype Connect link; protected links fall back to manual upload).
2. The file is held in a **temporary folder only**, audio is extracted (FFmpeg), and sent to the AI provider (Gemini). The provider's copy is deleted right after.
3. **The video is deleted when processing ends** (success or failure). Only the transcript, scores and evidence are stored in the database.
4. Speaker roles are auto-confirmed only when the AI is very sure; otherwise you confirm Reviewer/Candidate on a screen before evaluation runs.
5. Scores are verified: every quote and timestamp cited by the AI is checked against the transcript. Unverifiable evidence is removed and the category becomes **Not Assessable** (never zero).
6. Overall score = sum of `(score/5) x weight` over assessable categories, normalized to 100 and shown with rubric coverage. Management can override any category with a reason; the AI score is always kept.

Rubric: Question Quality 20, Depth & Probing 20, Understanding Responses 15, Structure 15, Communication 10, Time Management 10, Professionalism & Fairness 10.

## Requirements

- Docker Desktop **or** Python 3.12+ and Node 20+
- A Gemini API key (https://aistudio.google.com/apikey)
- FFmpeg recommended for native runs (`brew install ffmpeg`); included in the Docker image

## Option A: Docker Compose

```bash
cp .env.example .env        # set SECRET_KEY, ADMIN_PASSWORD and GEMINI_API_KEY
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000
- API docs: http://localhost:8000/docs

Migrations and the admin user are created automatically at backend start. Services: PostgreSQL, backend (processing runs in a background worker pool inside it, no Redis needed for ~100 interviews), frontend. Media temp files live on `tmpfs` (RAM), never on your disk.

## Option B: Native on macOS

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env     # set GEMINI_API_KEY, SECRET_KEY
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

Log in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env`, then: **Reviewers -> Add reviewer -> Recordings -> Submit recording**.

## Tests

```bash
cd backend && source .venv/bin/activate && pytest -q
cd frontend && npm run build        # type-checks the UI
```

Tests use a fake AI provider; no API key or network needed. They cover auth/RBAC, CRUD, upload validation, SSRF checks, duplicate prevention, the full pipeline, temp-file cleanup, speaker confirmation, hallucinated-evidence rejection, score math, human override, reports and analytics.

## API

Interactive docs at `/docs`. Main endpoints: `/api/auth/*`, `/api/reviewers`, `/api/interviews`, `/api/recordings` (`import-link`, `upload`, `{id}`, `{id}/status`, `{id}/identify-speakers`, `{id}/evaluate`, `{id}/review`), `/api/reports/{recording_id}/pdf|excel`, `/api/reports/export/excel`, `/api/analytics/overview|reviewers|reviewers/{id}`.

Roles: **admin** (everything), **management** (read, analytics, reports, human review), **reviewer** (own interviews only).

## Design notes and limits

- Recordings are not kept, so the analysis screen has no video player; evidence timestamps jump to the transcript line. To re-run, upload the video again.
- Provider adapters live in `backend/app/ai/providers`; add one and select it with `LLM_PROVIDER`.
- Long recordings are split into 25-minute chunks (needs FFmpeg) and merged chronologically. Speaker labels across chunks are best-effort, so check the speaker screen on long interviews.
- PDF export: Malayalam text needs a Unicode font (set `PDF_FONT_PATH`; Docker installs Noto) and ReportLab does not shape complex scripts perfectly. Use the Excel report for exact Malayalam quotes.
- Comparisons are flagged until a reviewer has `MIN_REVIEWER_SAMPLE` (default 5) evaluated interviews, and when job roles differ.
- Set a strong `SECRET_KEY`, and `COOKIE_SECURE=true` behind HTTPS.
- Phase 5 (validating AI scores against human assessments on ~5 real interviews) needs your real recordings and API key; do it before processing the rest.
