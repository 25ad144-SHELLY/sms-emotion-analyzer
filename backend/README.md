# EMOTIS backend

A FastAPI service around the trained [models](#models). It never trains or changes them.

Run everything from the repository root:

```powershell
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --env-file .env
.venv\Scripts\python.exe -m pytest backend/tests
```

Documentation: http://127.0.0.1:8000/docs (the page loads its styling from the internet)

| Endpoint | Purpose |
|---|---|
| `POST /api/predict` | One message: `{"text": "..."}` |
| `POST /api/batch-predict` | 1 to 100 messages: `{"texts": ["...", "..."]}` |
| `POST /api/explain` | One message with the contribution of each word: `{"text": "...", "top_n": 10}` |
| `GET /api/health` | 200 if the model works, otherwise 503 |
| `POST /api/auth/signup` | Create an account and log in: `{"full_name": "...", "email": "...", "password": "..."}` |
| `POST /api/auth/login` | Log in: `{"email": "...", "password": "..."}` |
| `POST /api/auth/logout` | End this session |
| `GET /api/auth/me` | The account that is logged in, or error 401 |
| `PATCH /api/auth/me` | Turn saving on or off: `{"save_history": false}` |
| `GET /api/history` | The user's saved messages and file totals, newest first |
| `DELETE /api/history` | Delete all of it |
| `DELETE /api/history/messages/{id}`, `/api/history/files/{id}` | Delete one entry |
| `POST /api/history/files` | Save the name and totals of an analyzed file, never its messages |
| `POST /api/history/import` | Add the history an older version kept in the browser |

`/api/explain` returns `received_at` and `analyzed_at` like `/api/predict`, and also `message_parts`: the original message split up, showing which terms each part belongs to.

Messages can have up to 2,000 characters. Errors look like `{"error": {"code": "...", "message": "..."}}`.

## Models
| `EMOTIS_MODEL` | Files in `models` | Reads |
|---|---|---|
| `v2` (default) | `v2/feature_extractor.joblib`, `v2/linear_svm.joblib` | Words, word pairs and sequences of 3 to 5 characters |
| `v1` | `baseline_best.joblib` | Words and word pairs |
| `v3` | `v3/feature_extractor.joblib`, `v3/linear_svm.joblib` | Like V2, with a seventh emotion, neutral. **Not available yet** |

**To go back to V1**, set `EMOTIS_MODEL=v1` and restart the server. `/api/health` names the model in use. Replies have the same
fields for both, and the files are only loaded if their SHA-256 is the expected one.

In V2, `/api/explain` lists whole words. The effect of a word pair or character sequence is shared among the words it covers
(`app/model_v2.py`). That split is a choice, but the starting score plus all words is exactly the model's score.

**V3** has not been trained, because its [dataset is not ready](../experiments/v3/README.md). The server refuses to start with
`EMOTIS_MODEL=v3` until its SHA-256 values and threshold are in `app/config.py`. `/api/health` lists the emotions of the model in
use, and the website follows that list. Scores from V1 and V2 leave neutral out.

Saved history does not say which model gave an answer. Results saved before the change keep V1's answers.

## Database
Accounts and history are kept in PostgreSQL. Copy `.env.example` to `.env` and fill it in.
Alembic reads `DATABASE_URL` from the environment, so load `.env` first:

```powershell
.venv\Scripts\python.exe -m dotenv run -- .venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
```

The tables are in `app/models.py` and their history in `migrations/versions`. The database tests make their own databases and
remove them again. Migration `0003` allows neutral. It can be undone only while no neutral result is saved, so that none is lost.
Without `EMOTIS_TEST_DATABASE_URL` they are skipped, except on GitHub, where they fail.

## Accounts
- Passwords have 10 to 128 characters and are stored as Argon2id hashes.
- A session is a signed token in an `HttpOnly` cookie. It lasts 8 hours. Logging out ends it on the server too.
- Everything except the health check, signing up, logging in and logging out needs a login. Others get error 401.
- Every request that is not a `GET` needs an `Origin` listed in `EMOTIS_ALLOWED_ORIGINS` and the header `X-EMOTIS-Request: 1`.
  This stops other websites from acting for someone who is logged in. Others get error 403.
- There is no way to reset a forgotten password, because that needs an email service. Email addresses are not verified either.

## History
- `/api/predict` saves its result for the logged-in user, unless they turned saving off. `/api/explain` and `/api/batch-predict` save nothing.
- **Messages are stored as readable text**, so whoever runs the database can read them.
- The latest 200 messages and 50 files are kept for each user. A repeated message or file replaces its older entry.
- Every query is limited to the logged-in user in `app/history.py`. No endpoint accepts a user id, and someone else's entry gives the same error 404 as one that does not exist.
- A file's totals come from the website, because it sends large files in several requests. They only affect that user's own dashboard.

## Settings
| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | The PostgreSQL address. Secret |
| `EMOTIS_JWT_SECRET` | required | At least 32 random characters that sign the sessions. Secret. Changing it logs everyone out |
| `EMOTIS_COOKIE_SECURE` | `true` | `false` only for a website opened over plain HTTP on your own computer |
| `EMOTIS_SIGNUP_RATE_LIMIT` | `10` | `/api/auth/signup` requests per client and minute. `0` turns it off |
| `EMOTIS_LOGIN_RATE_LIMIT` | `30` | `/api/auth/login` requests per client and minute. `0` turns it off |
| `EMOTIS_LOGIN_EMAIL_RATE_LIMIT` | `5` | Login attempts per email and minute, from all clients together. `0` turns it off |
| `EMOTIS_MODEL` | `v2` | `v1` goes back to the earlier model. `v3` is refused until it is released |
| `EMOTIS_MARGIN_THRESHOLD` | the model's own, `0.648` for V1 and V2 | Margins below this are `uncertain`. Provisional: checked on Twitter messages for both models, not on SMS |
| `EMOTIS_ALLOWED_ORIGINS` | none | Comma-separated browser origins, such as `http://localhost:5173` |
| `EMOTIS_ALLOWED_HOSTS` | `127.0.0.1,localhost,[::1]` | Host names the server answers to. Others get error 400 |
| `EMOTIS_RATE_LIMIT` | `60` | `/api/predict` and `/api/explain` requests per client and minute, counted together. `0` turns it off |
| `EMOTIS_BATCH_RATE_LIMIT` | `10` | `/api/batch-predict` requests per client and minute, counted together with `/api/history/import`. `0` turns it off |
| `EMOTIS_TRUSTED_PROXIES` | `0` | How many proxies in front of the server add to `X-Forwarded-For`. `0` ignores that header |

## Rate limit
Requests over the limit get error 429 with the code `rate_limited`, and `Retry-After` says how many seconds to wait. Invalid
requests count, refused ones do not. `/api/health` and `OPTIONS` requests have no limit. Counts are kept in memory for up to
5,000 clients per limit. Beyond that, the one that has been quiet longest is forgotten. They start again when the server does.

**Which address counts.** Each proxy adds the address it was contacted from to the right end of `X-Forwarded-For`. With
`EMOTIS_TRUSTED_PROXIES=N`, the server uses the Nth entry from the right. Entries further left can be made up by the client
and are never used. With `N=2`, `fake, 203.0.113.9, 10.0.0.1` gives `203.0.113.9`. If the header is missing, has fewer than N
entries, or one of the last N is not an IP address, the address of the connection is used. IPv6 addresses count per /64 network.

**Behind a proxy such as Render**, start the server with `--no-proxy-headers`. Render sets `FORWARDED_ALLOW_IPS=*`, which
makes Uvicorn use the first entry, and a client can make that one up:

```
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT --no-proxy-headers
```

**On Render, keep `EMOTIS_TRUSTED_PROXIES=0`.** All visitors then share each limit, for example 10 sign-ups a minute together. The
website passes requests on to the backend, but the backend's own address is open too, and requests sent there go through fewer proxies.
A number that fits the website would let clients who use the backend directly make up their address.

To check the deployed server, send more than 10 sign-ups in a minute straight to the backend, with a different made-up
`X-Forwarded-For` each time. The last ones must get error 429. No account is made, because the requests are empty:

```powershell
1..12 | ForEach-Object { curl.exe -s -o NUL -w "%{http_code} " -H "X-Forwarded-For: 203.0.113.$_" -H "Content-Type: application/json" -d "{}" https://emotis-api.onrender.com/api/auth/signup }
```

Login attempts are also limited per email address, which does not depend on proxies.

## Hosting on Render
See the [deployment steps](../docs/deployment.md). The free plan stops the server after 15 minutes without visitors. The next visitor
waits while it starts, and the website says so. Messages are sent to Render's servers, so the website asks visitors to leave out
private details.

## Limits
- Scores and margins are not probabilities.
- The model does not understand negation: "I'm not happy" is still predicted as joy. A rule spots that the deciding word is
  negated, sets the status to `uncertain` and adds `possible_negation`. It can miss cases or warn without need.
- V1 and V2 have no neutral class. Many neutral messages come out as `uncertain`, but some, such as "ok" and "The bus is at gate 4.", do not.
- The model ignores emoji.
- Bodies over about 2.4 MB, more than the largest valid batch needs, get error 413.
- Anyone can create an account. The rate limit does not stop many addresses at once.
- Message texts are never logged.
- No reply may be kept by a cache (`Cache-Control: no-store`), because the website's host passes replies on.
