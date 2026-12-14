---
name: api-endpoints
description: Expense Tracker API v2.0 endpoint map — all 34 routes under /api/v1 with methods, auth requirements, and payload/validation rules. Use when asked what endpoints exist, how to call the API, what auth a route needs, or when implementing/testing API calls.
---

# Expense Tracker API — Endpoint Map

Base URL: `http://localhost:5000` · Prefix: `/api/v1` · Auth: `Authorization: Bearer <access_token>` (🔒 = required).
Every response: `{success, message, data}` via `APIResponse` (`app/utils/response.py`).

## Auth — `app/routes/auth.py` (blueprint `auth_bp`, prefix `/auth`)

| Method | Path | Auth | Body / notes | Rate limit |
|---|---|---|---|---|
| POST | `/auth/signup` | – | `{username, email, password}` → 201 `{access_token, refresh_token, user}` | 3000/hr |
| POST | `/auth/login` | – | `{username` or `email, password}` → tokens; failures tracked | 500/min |
| POST | `/auth/refresh` | – | `{refresh_token}` → new pair | 1000/min |
| POST | `/auth/logout` | 🔒 | revokes refresh token, blacklists access token | 1000/min |
| GET | `/auth/validate` | 🔒 | validates current token | default |
| GET | `/auth/health` | – | `{status, checks:{database, service}, version}` | default |

Global limiter defaults (incl. all other routes): 2000/day, 500/hr.

## Users — `app/routes/users.py` (prefix `/users`, all 🔒)

| Method | Path | Notes |
|---|---|---|
| GET | `/users/` | current profile (`get_user_profile`) |
| PUT | `/users/profile` | update profile (`update_user_profile`) |
| POST | `/users/change-password` | change password |
| GET | `/users/list` | list users |
| GET | `/users/fetchAllNames` | all registered usernames |
| GET | `/users/search?q=` | search users |
| GET | `/users/stats` | user stats |

## Groups — `app/routes/groups.py` (prefix `/groups`, all 🔒)

| Method | Path | Notes |
|---|---|---|
| POST | `/groups/` | create; creator becomes owner |
| GET | `/groups/` | my groups |
| GET | `/groups/search?q=` | search groups |
| GET | `/groups/available` | groups open to join |
| GET | `/groups/<group_id>` | detail (members only) |
| PUT | `/groups/<group_id>` | update (owner only) |
| DELETE | `/groups/<group_id>` | delete (owner only) |
| POST | `/groups/<group_id>/invitations` | invite by username |
| POST | `/groups/invitations/<invite_id>/accept` | accept |
| POST | `/groups/invitations/<invite_id>/reject` | reject |
| POST | `/groups/<group_id>/invitations/<invite_id>/resend` | owner resend |
| GET | `/groups/<group_id>/invitations/pending` | owner view |
| GET | `/groups/invitations/my-invitations` | invitations to me |
| POST | `/groups/<group_id>/members` | owner adds member directly |
| DELETE | `/groups/<group_id>/members/<username>` | owner removes member |
| POST | `/groups/<group_id>/join-requests` | request to join |
| POST | `/groups/join-requests/<request_id>/approve` | owner approves |
| POST | `/groups/join-requests/<request_id>/reject` | owner rejects |
| GET | `/groups/<group_id>/join-requests/pending` | owner view |

IDs are Mongo ObjectId strings. Group name: 3–50 chars `[A-Za-z0-9\s_-]`.

## Expenses — `app/routes/expenses.py` (prefix `/expenses`, all 🔒)

| Method | Path | Notes |
|---|---|---|
| POST | `/expenses/` | create; amount > 0; equal split among members (`Expense.create_equal_shares`) |
| GET | `/expenses/` | list (filterable) |
| GET | `/expenses/my-expenses` | expenses where I'm payer or debtor |
| GET | `/expenses/settled` | settled only |
| GET | `/expenses/deleted` | soft-deleted only |
| GET | `/expenses/<expense_id>` | detail + shares |
| PUT | `/expenses/<expense_id>` | update |
| DELETE | `/expenses/<expense_id>` | soft-delete (`Expense.soft_delete`) |
| POST | `/expenses/<expense_id>/settle` | mark share(s) paid (`mark_as_paid`) |
| POST | `/expenses/<expense_id>/restore` | un-delete |

Exact create/update payload fields: read the handler in `app/routes/expenses.py` (title/description, amount, group_id, paid_by) — don't guess; confirm against the code before sending.

## Rules that apply everywhere

- **Validation** (`app/utils/validators.py`): username 3–30 chars, starts with letter, `[A-Za-z0-9_-]`; email regex; password ≥8 with upper+lower+digit+special `[!@#$%^&*(),.?":{}|<>]`; amount > 0.
- **Sanitize:** routes call `sanitize_mongo_input(request.json)` (strips `$`/`.` from keys) — replicate this pattern in new handlers.
- **Errors:** `APIResponse.bad_request/unauthorized/forbidden/not_found/validation_error/conflict/server_error`; global handlers in `app/middleware/error_handler.py` (404/500/422/generic).
- **Auth decorators:** `@token_required` → `current_user` (username), `user_id`, `role` in request context; `@admin_required` for admins. Owner checks are inline in groups/expenses handlers.
- **Tokens:** access `JWT_EXPIRY_HOURS` (24h), refresh `JWT_REFRESH_EXPIRY_DAYS` (30d); refresh tokens stored hashed in `refresh_tokens`, access tokens blacklisted on logout.
- **Source of truth:** routes + models. `app/services/*_service.py` duplicates this logic but is **not called by routes** — update both or flag drift (see CLAUDE.md).

## Calling it (Windows-safe)

```bash
python -c "import urllib.request,json; print(json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health').read())['data']['status'])"
```

Avoid bare `curl` in PowerShell (alias for `Invoke-WebRequest`); use `Invoke-RestMethod` or Python urllib.
