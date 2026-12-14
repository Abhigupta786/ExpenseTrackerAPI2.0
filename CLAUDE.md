# CLAUDE.md — Expense Tracker API v2.0

Instructions for Claude Code working in this folder. Human-facing docs: `README.md`.

## What this is

Flask REST API for a shared expense tracker: users, groups (with invitations + join requests), and expenses with equal splitting and settlement. MongoDB via pymongo (no ORM), JWT access/refresh auth, bcrypt passwords, flask-limiter rate limiting, CORS for the `expanse-tracker/` frontend in the parent workspace.

## Repo layout (this folder = `ExpenseTrackerAPI2.0/`)

```
app.py              Dev entry point. Loads .env, aborts if MONGODB_URI missing, runs create_app() on 0.0.0.0:5000.
run.py              Alternate dev entry point (same thing, dotenv optional).
wsgi.py             PRODUCTION entry point for gunicorn/Render (app:app is ambiguous — app.py vs app/ package).
run_api.py          One-shot helper: starts server, health-checks, creates test user, blocks on Ctrl+C.
main.py             Stub ("Hello from backend!") — not used by the API.
app/
  __init__.py       create_app() factory: config, CORS, limiter, Mongo client, indexes, blueprints, error handlers.
  config.py         Config / DevelopmentConfig / ProductionConfig + get_config() (ENVIRONMENT env var).
  extensions.py     Shared `limiter` (Redis via REDIS_URL, else memory://).
  models/           Domain classes User, Group (+GroupMember, GroupInvitation, JoinRequest),
                    Expense (+ExpenseShare). Each has validate(), to_dict(), to_api_response(), from_dict().
  routes/           Blueprints mounted under /api/v1: auth.py, users.py, groups.py, expenses.py.
  services/         AuthService/UserService/GroupService/ExpenseService — parallel logic NOT currently
                    called by routes (routes query Mongo directly). Keep in sync or treat routes as truth.
  middleware/       error_handler.py: handle_404/500/validation/generic → APIResponse JSON.
  utils/            auth.py (JWT gen, @token_required/@admin_required, login-attempt tracking, token
                    blacklist/refresh store), response.py (APIResponse), validators.py (password/email/
                    username/group-name/amount rules + sanitize_mongo_input).
test_env.py         Manual script: verifies .env loading.   test_fixes.py  Manual model regression script.
render.yaml         Render deploy: gunicorn -w 2 -b 0.0.0.0:$PORT wsgi:app, health /api/v1/auth/health.
.claude/skills/     Claude Code skills (run-api). See "Skills" below.
```

## ⚠️ Known architectural quirk — routes bypass services

`app/routes/*.py` talk to Mongo collections (`current_app.users_collection`, `groups_collection`, etc.) directly and duplicate much of `app/services/*_service.py`. The services layer is dead code today (no imports from routes). Conventions:

- When changing behavior, **routes + models are the source of truth**; update the matching service too, or note the drift. Don't refactor mid-task unless asked.
- Models (`validate()`, `to_api_response()`) ARE used by routes — keep them consistent.

## Run / verify / test

```powershell
# from this folder:
.\.venv\Scripts\python.exe app.py                      # dev server → http://localhost:5000
python -c "import urllib.request,json; print(json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health',timeout=5).read())['data']['status'])"   # expect: healthy
.\.venv\Scripts\python.exe test_env.py                 # .env sanity check
.\.venv\Scripts\python.exe test_fixes.py               # model checks (user hash/validation, expense shares, group flows)
```

Or use the `/run-api` skill (`.claude/skills/run-api/SKILL.md`).

**Windows traps:** bare `curl` = `Invoke-WebRequest` alias (use `Invoke-RestMethod` or Python urllib); `&` backgrounding is illegal in PowerShell (use Start-Process or a background task); quote paths with spaces.

## Conventions

- **Responses:** always `app.utils.response.APIResponse` (`success/error/paginated/unauthorized/forbidden/not_found/bad_request/validation_error/conflict/server_error`) → `{success, message, data}`. Error handlers in `middleware/error_handler.py` return the same shape.
- **Auth:** protect routes with `@token_required` (from `app/utils/auth.py`); it injects `current_user` (username) + `user_id`/`role`. Owner/admin checks live in the route (see groups.py).
- **Validation:** reuse `app/utils/validators.py`; always run `sanitize_mongo_input(request.json)` before touching request data (NoSQL-injection guard — strips `$`/`.` from keys).
- **Passwords:** 8+ chars, upper+lower+digit+special (`!@#$%^&*(),.?":{}|<>`); bcrypt `$2b$` hashes; never double-hash a loaded hash (`User.from_dict` / `_skip_hash` pattern).
- **Rate limits:** `limiter` from `app/extensions.py`; auth routes carry per-route limits (signup 3000/hr, login 500/min, refresh/logout 1000/min); defaults 2000/day, 500/hr.
- **Mongo collections** (created/indexed in `app/__init__.py`): `users` (unique username), `groups`, `expenses`, `group_invitations`, `join_requests`, `login_attempts`, `refresh_tokens`, token blacklist.
- **Tokens/IDs:** JWT access `JWT_EXPIRY_HOURS` (default 24h), refresh `JWT_REFRESH_EXPIRY_DAYS` (default 30d); Mongo `_id` ObjectIds serialized via models' `to_api_response()`.

## Endpoints (summary — see README.md for payloads)

Prefix `/api/v1`. Auth: `POST /auth/signup|login|refresh|logout`, `GET /auth/validate|health`.
Users: `GET /users/`, `PUT /users/profile`, `POST /users/change-password`, `GET /users/list|fetchAllNames|search|stats`.
Groups: `POST|GET /groups/`, `GET /groups/search|available`, `GET|PUT|DELETE /groups/<id>`, invitations (`POST /groups/<id>/invitations`, accept/reject/resend, `GET .../invitations/pending`, `GET /groups/invitations/my-invitations`), members (`POST` add, `DELETE /groups/<id>/members/<username>`), join requests (`POST /groups/<id>/join-requests`, approve/reject, `GET .../join-requests/pending`).
Expenses: `POST|GET /expenses/`, `GET /expenses/my-expenses|settled|deleted`, `GET|PUT|DELETE /expenses/<id>`, `POST /expenses/<id>/settle|restore`.

## Config / env

Keys (see `.env.example`): `MONGODB_URI` (required), `SECRET_KEY`, `JWT_EXPIRY_HOURS`, `JWT_REFRESH_EXPIRY_DAYS`, `CORS_ORIGINS`, `ENVIRONMENT`, `DEBUG`, `PORT`, `HOST`, `FLASK_APP`, optional `REDIS_URL`. Never print or commit secret values; report only missing key names.

## Deploy

Render via `render.yaml` (`pip install -r requirements.txt`, `gunicorn -w 2 -b 0.0.0.0:$PORT wsgi:app`). Python 3.12.7 pinned in `.python-version`/render; local venv is 3.11 — both fine (`requires-python >=3.11`).

## Skills (`.claude/skills/`)

- `run-api` — start/verify the server (+ optional test user). Invoke when asked to run/start/restart this API.
- `api-endpoints` — endpoint map with auth requirements and payload rules.
- `create-user` — create a user (password rules, signup payload, token handling).
- `testing` — how to run test_env.py/test_fixes.py and add checks.
