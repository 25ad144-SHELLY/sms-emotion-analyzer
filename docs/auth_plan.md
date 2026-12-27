# EMOTIS accounts: implementation plan

Status: **waiting for approval**. Nothing below is built yet.

## What exists today (inspected 26 December 2026)

| Area | Finding |
|---|---|
| Baseline tests | Backend 247 passed, 4 expected failures. Frontend 198 passed in 14 files. |
| API | `POST /api/predict`, `/api/batch-predict`, `/api/explain` and `GET /api/health`. No login. CORS allows no cookies and only GET and POST. |
| Routes | `/`, `/dashboard`, `/analyze`, `/explain`, `/batch`, `/history` in `App.tsx`. All are open. |
| History | `frontend/src/lib/history.ts` keeps everything in `localStorage` under `emotis.history`: 200 messages, 50 files, and the "Save new results" switch. |
| Dashboard | Calculated in the browser from that same history. |
| Batch | The browser sends a file in groups of 100, so the server never sees a whole file or its name. |
| Hosting | Website on GitHub Pages. Backend live at `https://emotis-api.onrender.com`, deployed automatically from `development`. |
| This computer | No PostgreSQL and no Docker. |

## Decisions that need approval

### 1. Where the website is served
The website and the API must share one address for login cookies to be dependable. `github.io` and `onrender.com` count as different
sites, so a login cookie between them would be a third-party cookie, which some browsers and private windows block.

| Option | Result |
|---|---|
| **A. Render static site that forwards `/api/*` to the backend (recommended)** | Login cookies are first-party (`SameSite=Lax`). The page still opens while the backend sleeps. GitHub Pages becomes a link to the new address. |
| B. Stay on GitHub Pages with `SameSite=None` cookies | No move, but login will fail for some visitors. |
| C. Own domain, such as `app.` and `api.` | Also dependable, but needs a paid domain. |

Render documents full URLs as rewrite destinations. That cookies and client addresses pass through correctly must be tested once deployed.

### 2. A PostgreSQL database
- **Development and tests:** install PostgreSQL on this computer. The isolation tests should run on the real database, not SQLite.
- **Production:** Render's free database **expires 30 days after creation** and is deleted after a further 14 days. Real accounts need a paid
  plan or another PostgreSQL host.

### 3. Message texts will be stored on the server
Today the site promises that EMOTIS does not save messages online. Saved history needs the `message` column, so that promise ends and the
privacy text must change. "Save new results" stays, as a setting of the account.

## Database

Ids are random UUIDs, times are UTC, and deleting a user deletes their records.

| Table | Columns |
|---|---|
| `users` | `id`, `full_name`, `email` (unique, stored in lower case), `password_hash`, `created_at`, `updated_at`, **`save_history`** |
| `predictions` | `id`, `user_id`, `message`, `predicted_emotion`, `confidence_status`, `margin`, `created_at` |
| `batch_history` | `id`, `user_id`, `filename`, `total_messages`, `emotion_summary` (JSONB), `uncertain_count`, `created_at`, **`skipped_count`** |
| **`revoked_tokens`** | `jti`, `expires_at` |

Bold items are additions to the requested schema:
- `save_history` keeps the existing switch.
- `skipped_count` keeps the "skipped" number History already shows.
- `revoked_tokens` makes logout end a session for real. A JWT alone stays valid until it expires.

`confidence_status` holds `confident`, `uncertain` or `negated`, the three states the interface shows. Both history tables get an index on
`(user_id, created_at)` and check constraints for emotions, states and counts.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/signup`, `/login`, `/logout`, `GET /api/auth/me` | As requested. Signup also logs in. |
| `PATCH /api/auth/me` | Turn saving on or off |
| `GET /api/history` | The user's messages and files |
| `DELETE /api/history` | Clear all of the user's history |
| `DELETE /api/history/messages/{id}`, `/files/{id}` | Remove one. Another user's id gives 404, the same as an unknown id. |
| `POST /api/history/files` | Save a finished file's name and totals |
| `POST /api/history/import` | Bring in old browser history, only when the user asks |

- `predict`, `explain` and `batch-predict` will need a login. Their replies do not change. `/api/health` stays open for Render.
- `/api/predict` saves the result for the logged-in user. `/api/explain` and `/api/batch-predict` save nothing, as now.
- File totals come from the browser, because no request contains the whole file. They can only affect that user's own dashboard.
- The current rules stay: 200 messages, 50 files, and a repeated message replaces its older entry. Search, filters, sorting and the dashboard
  can then keep their code, fed only with the user's own records.

## Security

- **Passwords:** Argon2id with 19 MiB of memory, because the free server has 512 MB. 10 to 128 characters.
- **Session:** a signed JWT that lasts 8 hours, in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie. JavaScript never sees it.
- **CSRF:** every request that changes something needs an allowed `Origin` and a custom header.
- **Ownership:** every history query filters by the user id from the cookie. No endpoint accepts a user id.
- **Login errors:** the same message and similar timing for an unknown email and a wrong password. Signup does reveal that an email is taken, as requested.
- **Rate limits:** login per email and per address, signup per address. All visitors may currently share one address behind Render
  (`EMOTIS_TRUSTED_PROXIES=0`), so the number of proxies must be measured before the address limits are made strict.
- **Secrets:** `DATABASE_URL` and `EMOTIS_JWT_SECRET` come only from the environment. The server refuses to start without them.

## Website

- `/` shows the new Welcome page when logged out and the existing Home when logged in. `/login` and `/signup` are new.
- Every other page needs a login. After login, people go to the Dashboard.
- On refresh, the site asks `/api/auth/me` before showing anything private. An expired session leads to login.
- Logout also clears a running batch, results on screen and messages waiting for Explain, so the next user of the tab sees none of them.
- **No "Forgot password" page.** A safe one needs an email service, and there is none.
- **Old browser history is not deleted.** After login, a notice offers to import it. It is never automatic, because a shared computer may hold someone else's messages.

## Files

| Area | New | Changed |
|---|---|---|
| Backend | `db.py`, `models.py`, `security.py`, `auth_routes.py`, `history_routes.py`, `migrations/`, `alembic.ini` | `config.py`, `main.py`, `routes.py`, `schemas.py`, `requirements.txt` |
| Website | `pages/Welcome`, `Login`, `Signup`, `hooks/useAuth`, `api/auth`, `api/history` | `App.tsx`, `client.ts`, `history.ts`, `useBatch.ts`, `Sidebar`, `History`, `Analyzer`, `PrivacyNote` |
| Tests | Sign-in, isolation and migration tests on PostgreSQL; page and route tests | `conftest.py`, and the website tests that check `localStorage` |
| Deployment | `.env.example` | `render.yaml`, `tests.yml`, the READMEs |

`ml/` and `models/` are not touched. New Python packages: SQLAlchemy, Alembic, psycopg, argon2-cffi and PyJWT.

Existing tests that check browser storage, mainly in `history.test.tsx`, must be rewritten to expect server storage. The behaviour they
protect is kept, and the final report will list each changed test.

## Order of work

1. Database models and first migration, tested up and down.
2. Sign-in endpoints and their tests.
3. History endpoints, login on the prediction endpoints, and tests that user A cannot read, change or delete user B's records.
4. Website sign-in pages and protected routes.
5. Server history, dashboard and import.
6. All old and new tests, then a check in the browser with two accounts.
7. Deployment files and instructions.

**Do not merge into `development` before the database and secrets exist on Render.** The backend deploys from that branch automatically, and
would stop working without them. Render's free plan has no pre-deploy step, so migrations will run in the start command.
