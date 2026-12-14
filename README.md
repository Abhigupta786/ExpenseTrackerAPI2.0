# Expense Tracker API v2.0

Flask + MongoDB REST API for a shared expense tracker — accounts, groups with invitations/join-requests, and expenses with equal splitting and settlement. Serves the `expanse-tracker/` frontend in the parent folder.

- **Base URL (dev):** `http://localhost:5000` · **API prefix:** `/api/v1`
- **Stack:** Flask 3.1 · pymongo · PyJWT · bcrypt · flask-limiter (Redis optional) · flask-cors
- **Python:** ≥ 3.11 (Render pins 3.12.7)

---

## Quick start

```powershell
cd ExpenseTrackerAPI2.0
Copy-Item .env.example .env        # then fill in MONGODB_URI + SECRET_KEY
.\.venv\Scripts\python.exe app.py  # → Running on http://127.0.0.1:5000
```

Health check (expect `"status": "healthy"`):

```bash
python -c "import urllib.request,json; print(json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health').read())['data']['status'])"
```

> Windows note: PowerShell's `curl` is an alias for `Invoke-WebRequest`. Use `Invoke-RestMethod` or Python (above). Quote paths containing spaces.

One-shot alternative: `python run_api.py` starts the server, health-checks it, and creates a demo user (blocks on Ctrl+C).

## Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `MONGODB_URI` | ✅ | — | Mongo connection string (app exits at startup if missing) |
| `SECRET_KEY` | ✅ | — | JWT signing secret |
| `JWT_EXPIRY_HOURS` |  | `24` | Access-token lifetime |
| `JWT_REFRESH_EXPIRY_DAYS` |  | `30` | Refresh-token lifetime |
| `CORS_ORIGINS` |  | `*` | Comma-separated allowed origins (restrict in production) |
| `ENVIRONMENT` |  | `development` | `development` / `production` config profile |
| `DEBUG` |  | `False` | Flask debug/reloader |
| `PORT` / `HOST` |  | `5000` / `0.0.0.0` | Bind address |
| `FLASK_APP` |  | `app.py` | Flask CLI target |
| `REDIS_URL` |  | — | Rate-limiter storage; in-memory fallback if unset |

See `.env.example` for a ready-to-copy template. `.env` is gitignored — never commit it.

## Authentication

JWT bearer tokens. Send `Authorization: Bearer <access_token>` on protected routes.

- `POST /api/v1/auth/signup` — `{username, email, password}` → `201` with `access_token`, `refresh_token`, `user`.
- `POST /api/v1/auth/login` — `{username, password}` (email also accepted) → tokens. Repeated failures are tracked (`login_attempts`) and rate-limited.
- `POST /api/v1/auth/refresh` — `{refresh_token}` → new token pair.
- `POST /api/v1/auth/logout` — blacklists the access token / revokes the refresh token.
- `GET /api/v1/auth/validate` — checks the current access token (🔒 auth).
- `GET /api/v1/auth/health` — `{status, checks: {database, service}}` (no auth; used by Render).

**Password rules:** ≥ 8 chars, at least one uppercase, lowercase, digit, and special character (`!@#$%^&*(),.?":{}|<>`). Stored as bcrypt hashes.

**Rate limits:** signup 3000/hr, login 500/min, refresh/logout 1000/min; global defaults 2000/day, 500/hr (Redis-backed when `REDIS_URL` is set).

## Response format

Every response is JSON: `{ "success": bool, "message": str, "data": ... }` (built by `app/utils/response.py` → `APIResponse`). Errors use the same shape, e.g. `400` bad request, `401` unauthorized, `403` forbidden, `404` not found, `409` conflict, `422` validation, `500` server error.

## Endpoints

🔒 = requires access token. All paths prefixed with `/api/v1`.

### Auth — `/auth`
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/signup` | – | Register (returns tokens) |
| POST | `/auth/login` | – | Login (returns tokens) |
| POST | `/auth/refresh` | – | Exchange refresh token |
| POST | `/auth/logout` | 🔒 | Logout / revoke tokens |
| GET | `/auth/validate` | 🔒 | Validate current token |
| GET | `/auth/health` | – | Service + DB health |

### Users — `/users`
| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/users/` | 🔒 | Current user's profile |
| PUT | `/users/profile` | 🔒 | Update profile |
| POST | `/users/change-password` | 🔒 | Change password |
| GET | `/users/list` | 🔒 | List users |
| GET | `/users/fetchAllNames` | 🔒 | All registered usernames |
| GET | `/users/search?q=` | 🔒 | Search users |
| GET | `/users/stats` | 🔒 | User statistics |

### Groups — `/groups`
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/groups/` | 🔒 | Create group (creator = owner) |
| GET | `/groups/` | 🔒 | Groups the user belongs to |
| GET | `/groups/search?q=` | 🔒 | Search groups |
| GET | `/groups/available` | 🔒 | Groups available to join |
| GET | `/groups/<group_id>` | 🔒 | Group details (members only) |
| PUT | `/groups/<group_id>` | 🔒 | Update group (owner) |
| DELETE | `/groups/<group_id>` | 🔒 | Delete group (owner) |
| POST | `/groups/<group_id>/invitations` | 🔒 | Invite a member by username |
| POST | `/groups/invitations/<invite_id>/accept` | 🔒 | Accept invitation |
| POST | `/groups/invitations/<invite_id>/reject` | 🔒 | Reject invitation |
| POST | `/groups/<group_id>/invitations/<invite_id>/resend` | 🔒 | Resend invitation (owner) |
| GET | `/groups/<group_id>/invitations/pending` | 🔒 | Pending invitations (owner) |
| GET | `/groups/invitations/my-invitations` | 🔒 | Invitations sent to me |
| POST | `/groups/<group_id>/members` | 🔒 | Add member directly (owner) |
| DELETE | `/groups/<group_id>/members/<username>` | 🔒 | Remove member (owner) |
| POST | `/groups/<group_id>/join-requests` | 🔒 | Request to join a group |
| POST | `/groups/join-requests/<request_id>/approve` | 🔒 | Approve join request (owner) |
| POST | `/groups/join-requests/<request_id>/reject` | 🔒 | Reject join request (owner) |
| GET | `/groups/<group_id>/join-requests/pending` | 🔒 | Pending join requests (owner) |

`group_id` / `invite_id` / `request_id` are Mongo ObjectId strings. Group names: 3–50 chars, letters/digits/spaces/`_`/`-`.

### Expenses — `/expenses`
| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/expenses/` | 🔒 | Create expense (split equally among group members) |
| GET | `/expenses/` | 🔒 | List expenses (filterable) |
| GET | `/expenses/my-expenses` | 🔒 | Expenses involving me (paid or owed) |
| GET | `/expenses/settled` | 🔒 | Settled expenses |
| GET | `/expenses/deleted` | 🔒 | Soft-deleted expenses |
| GET | `/expenses/<expense_id>` | 🔒 | Expense detail + shares |
| PUT | `/expenses/<expense_id>` | 🔒 | Update expense |
| DELETE | `/expenses/<expense_id>` | 🔒 | Soft-delete expense |
| POST | `/expenses/<expense_id>/settle` | 🔒 | Mark a share paid / settle |
| POST | `/expenses/<expense_id>/restore` | 🔒 | Restore soft-deleted expense |

Expense create payload (amounts > 0): `{title/description, amount, group_id, paid_by, ...}` — see `app/routes/expenses.py` for exact fields. Deleting is soft: the expense moves to `/expenses/deleted` and can be restored; settling marks individual `ExpenseShare`s paid.

## Project structure

```
app.py / run.py       Dev entry points (run.py is the tolerant-dotenv variant)
wsgi.py               Production entry (gunicorn) — avoids the app.py vs app/ name collision
run_api.py            One-shot: start + health-check + create demo user
main.py               Unused stub
app/__init__.py       App factory: config, CORS, limiter, Mongo, indexes, blueprints, errors
app/config.py         Development/Production configs (get_config by ENVIRONMENT)
app/extensions.py     Shared rate limiter (Redis or memory)
app/models/           user.py · group.py · expense.py — validate / to_dict / to_api_response / from_dict
app/routes/           auth.py · users.py · groups.py · expenses.py (blueprints)
app/services/         Parallel service layer (routes currently query Mongo directly — see CLAUDE.md)
app/middleware/       Global error handlers → APIResponse JSON
app/utils/            auth.py (JWT, decorators, token store) · response.py · validators.py
test_env.py           .env loading check      test_fixes.py  Model regression checks
render.yaml           Render deployment (gunicorn wsgi:app)
pyproject.toml        uv project (deps mirror requirements.txt)
requirements*.txt     Runtime / dev dependencies
.env.example          Environment template (copy to .env)
CLAUDE.md             Agent instructions & conventions
.claude/skills/       Claude Code skills: run-api · api-endpoints · create-user · testing
```

**Data model:** Mongo collections `users` (unique `username`), `groups`, `expenses`, `group_invitations`, `join_requests`, `login_attempts`, `refresh_tokens`, + token blacklist. Indexes are created at startup in `app/__init__.py`.

## Testing

```powershell
.\.venv\Scripts\python.exe test_env.py     # verifies .env keys load
.\.venv\Scripts\python.exe test_fixes.py   # model checks: password hashing/validation,
                                           # expense equal-splitting, duplicate-member guard,
                                           # invitations & join requests
```

A pytest suite is scaffolded in `requirements-dev.txt` (pytest, pytest-flask, httpx…) but not yet populated — the two scripts above are the current checks. See the `testing` skill.

## Deployment (Render)

`render.yaml` provisions a free web service: `pip install -r requirements.txt` then `gunicorn -w 2 -b 0.0.0.0:$PORT wsgi:app`, health-checked at `/api/v1/auth/health`. Set `MONGODB_URI`, `SECRET_KEY`, `CORS_ORIGINS` in the Render dashboard (never in git). `wsgi.py` exists because `gunicorn app:app` collides — `app.py` (file) vs `app/` (package).

Local production-style run: `gunicorn -w 2 -b 0.0.0.0:5000 wsgi:app` (needs a POSIX shell; on Windows use `app.py`).

## Claude Code skills

In `.claude/skills/` — invoke by describing the task:

- **run-api** — start/verify the server (+ optional demo user)
- **api-endpoints** — full endpoint map, auth requirements, payload rules
- **create-user** — register a user (validation rules, token handling)
- **testing** — run the check scripts and the API health smoke test
