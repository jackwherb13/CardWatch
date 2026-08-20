# Phase 0.5 — Repo scaffolding

**Effort:** an hour or two
**AWS services:** none

## Goal

A running (empty) FastAPI app you can `curl localhost:8000/api/health` against, with the project structure Phase 1 onward will build into.

## Division of labor on this project

Per the project's own goal (Python + AWS fluency, not frontend), **Claude writes the frontend directly** (HTML/CSS/JS, `styles.css`) rather than teaching it exercise-by-exercise. **Jackson writes all Python** himself — Claude teaches/reviews/verifies, doesn't write those files. This phase is mostly scaffolding, so it's mostly Claude's to set up; Python logic starting in Phase 1 goes back to the usual teach-then-hand-over pattern.

## Tasks

- [ ] `git init`, `.gitignore` (`.venv/`, `__pycache__/`, `.env`, `data/`)
- [ ] `venv` + `requirements.txt` (fastapi, uvicorn, boto3, httpx, pandas, pytest, pydantic-settings)
- [ ] Folder layout:
  ```
  cardwatch/
    app/
      main.py          # FastAPI app, static file mount
      api/              # route modules, added per phase
      static/
        styles.css      # one file, no framework, no bundler
      templates/         # server-rendered HTML shells
    lambdas/             # one subfolder per Lambda, added per phase
    tests/
      fixtures/
    docs/
    SPEC.md
  ```
- [ ] `GET /api/health` → `{"status": "ok"}`
- [ ] Static file serving wired up (FastAPI `StaticFiles` mount)
- [ ] One `styles.css` — base reset, layout primitives (flex/grid helpers, spacing scale) reusable across the 5 pages that come later; no Tailwind, no build step
- [ ] Base HTML template shell (nav, `<link>` to `styles.css`) the 5 pages will extend

## Acceptance criteria

- `curl localhost:8000/api/health` returns `{"status": "ok"}`
- App runs via a single command (`uvicorn app.main:app --reload`) — no build step

## Decision

Plain CSS, no Tailwind — matches `SPEC.md` §3 ("no framework, no bundler") and the project's Python/AWS focus.
