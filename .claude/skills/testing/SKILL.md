---
name: testing
description: Test the Expense Tracker API v2.0 — run the existing check scripts (test_env.py, test_fixes.py), the health smoke test, and how to add new checks. Use when asked to test/verify/check the API, run tests, or validate a fix.
---

# Testing — Expense Tracker API v2.0

Work from `ExpenseTrackerAPI2.0/`. Use the venv python: `.venv\Scripts\python.exe` (Python 3.11 local; code requires ≥3.11).

## Existing checks (run these first)

These are standalone scripts (assert-based, print ✓/✗), **not** pytest — there is no populated test suite yet (`requirements-dev.txt` lists pytest/httpx for future use).

```powershell
.\.venv\Scripts\python.exe test_env.py
# Verifies .env exists and keys load: MONGODB_URI, SECRET_KEY, JWT_EXPIRY_HOURS,
# JWT_REFRESH_EXPIRY_DAYS, CORS_ORIGINS, ENVIRONMENT, DEBUG, REDIS_URL

.\.venv\Scripts\python.exe test_fixes.py
# Model regression checks:
#  - test_user_model: bcrypt hash on create, validate(), from_dict must NOT re-hash, weak passwords rejected
#  - test_expense_sharing: Expense.create_equal_shares splits evenly
#  - test_duplicate_member_check: Group.add_member rejects duplicates
#  - test_group_invitation: invitation add/accept flow
#  - test_join_request: JoinRequest approve/reject
```

## API smoke test (server must be running — see run-api skill)

```bash
python -c "import urllib.request,json; d=json.loads(urllib.request.urlopen('http://localhost:5000/api/v1/auth/health').read()); print(d['data']['status'], d['data']['checks'])"
# expect: healthy {'database': 'healthy', 'service': 'healthy'}
```

Then exercise a flow: signup (`create-user` skill) → `GET /api/v1/users/` with `Authorization: Bearer <access_token>` → create group → create expense. Watch the server console for request logs.

## Import/compile smoke test (no server needed)

```powershell
.\.venv\Scripts\python.exe -c "from app import create_app; a=create_app(); print('OK'); print(len(list(a.url_map.iter_rules())), 'routes')"
.\.venv\Scripts\python.exe -m py_compile app.py run_api.py   # catches syntax errors after edits
```

## Gotchas

- **`test_fixes.py` and `test_env.py` need no running server** (models/.env only), but `create_app()`/smoke tests need a valid `.env` (`MONGODB_URI`) — `app.py` exits early without it. Never paste secret values when reporting failures; name the missing key only.
- **Windows:** avoid bare `curl` in PowerShell (alias trap) — use `Invoke-RestMethod` or Python urllib. `&` backgrounding is illegal in PowerShell. Both check scripts force UTF-8 stdout (`sys.stdout.reconfigure`) because the cp1252 console crashes on ✓/❌ — if you add prints with unicode symbols to other scripts, do the same.
- **Known quirk:** `app/services/*_service.py` is not wired into routes — testing a service class does NOT prove the route works. Test through HTTP (or routes + models) for real coverage.
- Model passwords: `User.from_dict` with a `$2b$` hash must preserve it (double-hash bug guard) — covered in `test_user_model`.

## Adding new checks

Prefer extending `test_fixes.py` (fast, no DB) for model logic (`validate`, shares, membership), and add HTTP-level checks via urllib against a running server for routes. If you introduce a real pytest suite (`tests/`), add it alongside — keep the two scripts working.
