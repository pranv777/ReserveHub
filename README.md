# ReserveHub — Resource Booking & Waitlist

Members browse resources and time slots, book, cancel, and join a FIFO waitlist. Admins manage
resources and slots. When a confirmed booking is cancelled, the oldest eligible waitlist entry is
promoted in the same database transaction. The focus is **correctness under concurrency**:
double-booking is prevented by row locks plus database constraints, and booking is idempotent.

## Stack
React + TypeScript + Vite, React Router, TanStack Query, React Hook Form + Zod, Tailwind ·
FastAPI, SQLAlchemy 2, Alembic, PostgreSQL (Neon in production), PyJWT + argon2 (built-in email/password auth) · Pytest/HTTPX, Vitest/RTL, Playwright · Docker, GitHub Actions

## Architecture
```
Browser (React) --Bearer JWT--> FastAPI (/auth/register, /auth/login issue tokens; verifies JWT,
   |                                      loads role from profiles, enforces ownership)
   |  SQLAlchemy (one transaction per request, explicit commit)
   v
PostgreSQL (Neon in production): constraints, locks, idempotency, audit
```
Details: `docs/architecture.md`, `docs/database-design.md`, `docs/api-and-errors.md`, `docs/decisions/`.

## Roles
`member` (default for every new account) and `admin`. Roles live only in the `profiles` table and are
never read from token claims or request bodies. Promote an admin with SQL:
`UPDATE profiles SET role='admin' WHERE email='you@example.com';` or `database/sql/seed_admin.sql` (the profile row is created on first API call).

## Run locally
Prerequisites: Docker, Node 22, Python 3.11+.
```bash
docker compose up -d db                                   # Postgres on :5432

cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env     # set JWT_SECRET (see the comment in the file)
alembic upgrade head
uvicorn app.main:app --reload                             # http://localhost:8000/docs

cd frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```
**Make yourself admin:** register in the app, then
`psql postgresql://reservehub:reservehub@localhost:5432/reservehub -v email='you@example.com' -f database/sql/seed_admin.sql`.

Everything in Docker: `docker compose up --build` (needs `JWT_SECRET` in the root `.env`).

## Tests
```bash
scripts/run_backend_tests.sh                   # throwaway local Postgres (needs PostgreSQL binaries); or use local Supabase's DB: see docs/testing-and-evaluation.md
scripts/run_backend_tests.sh tests/unit        # layers: tests/unit, tests/integration, tests/concurrency
cd backend && ruff check . && mypy app
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
cd frontend && npm run e2e:smoke               # CI smoke; E2E_FULL=1 npm run e2e for full flows (see docs)
```
Evaluation (concurrency experiment, k6 load test): `docs/testing-and-evaluation.md`.

## Limitations / roadmap
Single-capacity booking only; no email/push delivery (in-app notifications); no rate limiting yet
(put one in front of the API in production); full-stack Playwright flows need a seeded Auth stack.
