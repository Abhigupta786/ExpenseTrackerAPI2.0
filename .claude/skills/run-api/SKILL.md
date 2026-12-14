---
name: run-api
description: Run the Expense Tracker API v2.0 Flask server and (optionally) create a test user. Use when asked to run, start, or restart the Expense Tracker / expanse API server.
---

# Run Expense Tracker API v2.0

The Flask API lives in `ExpenseTrackerAPI2.0/` (sibling of the `expanse-tracker/` frontend folder). The entry point is `app.py` in that folder; it loads `.env` (needs `MONGODB_URI`), builds the app via `app.create_app()`, and serves on `0.0.0.0:5000` by default (`PORT`/`HOST` env vars override).

## Steps

1. **Work from the API folder**, not the workspace parent:
   ```
   cd ExpenseTrackerAPI2.0
   ```

2. **Start the server with the project venv Python** (Python 3.11). PowerShell backgrounding notes: `&` is not allowed in PowerShell, and `curl` is an alias for `Invoke-WebRequest` — don't use bare `curl`. Either:
   - Run it as a long-lived background task: `.venv\Scripts\python.exe app.py` (with `run_in_background`), or
   - `Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "app.py" -WindowStyle Hidden`

   Successful startup prints `Starting Expense Tracker API on 0.0.0.0:5000` and `Running on http://127.0.0.1:5000`. A quick smoke test that the app imports correctly: `.venv\Scripts\python.exe -c "from app import create_app; create_app(); print('OK')"`.

3. **Verify it's healthy** (use Python/urllib — avoids the PowerShell `curl` alias trap):
   ```bash
   python -c "import urllib.request,json; print(json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health',timeout=5).read())['data']['status'])"
   ```
   Expect `healthy` (checks: `database: healthy`, `service: healthy`).
   Equivalent PowerShell: `Invoke-RestMethod http://localhost:5000/api/v1/auth/health`.

4. **(Optional) Create a test user** via `POST /api/v1/auth/signup` with JSON `{username, email, password}`. Password must be 8+ chars with upper, lower, digit, and special char (`!@#$%^&*(),.?":{}|<>`). Default test user: `testuser123` / `testuser123@example.com` / `TestUser123!`. A `User registered successfully` response returns `access_token`, `refresh_token`, and the user object (with `id`).

5. **Report** the base URL (default `http://localhost:5000`), health status, and — if created — the new user's username/email/id. Don't paste full tokens unless asked.

## One-shot helper

`run_api.py` in the API folder automates steps 1–4 (kills anything on port 5000, starts `app.py`, health-checks, then tries to create `testuser123`). Note it blocks on Ctrl+C at the end, so run it in the background.

## Troubleshooting

- `expanstracker` / `expense tracker api 2.0` is **not** a command — the user means "go inside `ExpenseTrackerAPI2.0` and run `python app.py`".
- If startup aborts with a `MONGODB_URI` warning, `.env` is missing/incomplete in `ExpenseTrackerAPI2.0/` — don't print secret values, just report the missing key names.
- To stop a stuck server, kill the process owning port 5000 (PowerShell: `Get-NetTCPConnection -LocalPort 5000` → `Stop-Process`).

## Endpoints (prefix `/api/v1`)

- `POST /auth/signup`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/validate`, `GET /auth/health`
- `/users` (profile, change-password, list, search, stats), `/groups`, `/expenses`
