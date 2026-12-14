---
name: create-user
description: Create a new Expense Tracker API v2.0 user via POST /api/v1/auth/signup (or login if it already exists). Use when asked to create/add/register a user, make test accounts, or get tokens for API testing.
---

# Create a User — Expense Tracker API v2.0

Endpoint: `POST http://localhost:5000/api/v1/auth/signup` (handler: `signup()` in `app/routes/auth.py`).
Prerequisite: API running — use the `run-api` skill first, or verify: `python -c "import urllib.request,json; print(json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health').read())['data']['status'])"` → `healthy`.

## Payload rules (validated server-side)

| Field | Rule |
|---|---|
| `username` | 3–30 chars, starts with a letter, letters/digits/`_`/`-` only; unique |
| `email` | valid email format; unique |
| `password` | ≥ 8 chars + uppercase + lowercase + digit + special (`!@#$%^&*(),.?":{}|<>`) |

Defaults if the user didn't specify: username `testuser123`, email `testuser123@example.com`, password `TestUser123!`.
If the username/email is taken, the API returns an error — fall back to `POST /api/v1/auth/login` with `{username, password}` (or `{email, password}`) to get tokens for the existing account. Passwords are bcrypt-hashed (`$2b$...`); never send a hash as the password.

## Call it (Python — Windows-safe)

```bash
python -c "
import urllib.request, json
data = json.dumps({'username':'testuser123','email':'testuser123@example.com','password':'TestUser123!'}).encode()
req = urllib.request.Request('http://localhost:5000/api/v1/auth/signup', data=data, headers={'Content-Type':'application/json'})
print(urllib.request.urlopen(req).read().decode())
"
```

PowerShell alternative: `Invoke-RestMethod -Method Post -Uri http://localhost:5000/api/v1/auth/signup -ContentType 'application/json' -Body '{"username":"testuser123","email":"testuser123@example.com","password":"TestUser123!"}'`
(Avoid bare `curl` in PowerShell — it's an alias for `Invoke-WebRequest` and fails without `-Uri`.)

## Success → report (don't paste full tokens unless asked)

`201` + `{success:true, message:"User registered successfully", data:{access_token, refresh_token, user}}`.
Report: username, email, user `id`, role, dateJoined, and that tokens were issued (show first ~20 chars only if useful). Access token lives `JWT_EXPIRY_HOURS` (24h), refresh `JWT_REFRESH_EXPIRY_DAYS` (30d).

## Errors to expect

- `400` — missing/empty fields, or username/email already exists → try login instead.
- `422` — validation failed (username/email/password rule) → fix per table above. Message comes from `user.validate()` / `validators.py`.
- `429` — rate limited (signup 3000/hr, login 500/min) → wait and retry.

## Quick alternative

`python run_api.py` from `ExpenseTrackerAPI2.0/` starts the server AND attempts this exact signup.
