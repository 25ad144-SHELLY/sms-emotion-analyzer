# EMOTIS backend

A FastAPI service around the existing Phase 2 model (`models/baseline_best.joblib`). It never trains or changes a model.

Run everything from the repository root:

```powershell
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
.venv\Scripts\python.exe -m pytest backend/tests
```

Documentation: http://127.0.0.1:8000/docs (the page loads its styling from the internet)

| Endpoint | Purpose |
|---|---|
| `POST /api/predict` | One message: `{"text": "..."}` |
| `POST /api/batch-predict` | 1 to 100 messages: `{"texts": ["...", "..."]}` |
| `POST /api/explain` | One message with exact term contributions: `{"text": "...", "top_n": 10}` |
| `GET /api/health` | 200 if the model works, otherwise 503 |

`/api/explain` also returns `message_parts`: the original message split up, showing which terms each part belongs to.

Messages can have up to 2,000 characters. Errors look like `{"error": {"code": "...", "message": "..."}}`.

## Settings
| Variable | Default | Meaning |
|---|---|---|
| `EMOTIS_MARGIN_THRESHOLD` | `0.648` | Margins below this are `uncertain`. Provisional: chosen on training data, not SMS |
| `EMOTIS_ALLOWED_ORIGINS` | none | Comma-separated browser origins, such as `http://localhost:5173` |
| `EMOTIS_ALLOWED_HOSTS` | `127.0.0.1,localhost,[::1]` | Host names the server answers to. Others get error 400 |
| `EMOTIS_RATE_LIMIT` | `60` | `/api/predict` and `/api/explain` requests per client and minute, counted together. `0` turns it off |
| `EMOTIS_BATCH_RATE_LIMIT` | `10` | `/api/batch-predict` requests per client and minute. `0` turns it off |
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

How many entries Render adds has **not been verified**, so keep `EMOTIS_TRUSTED_PROXIES=0` at first. All visitors who arrive
through the same proxy then share one limit. To find the right number, raise it one step at a time and check both:

1. Requests with a different made-up `X-Forwarded-For` each time still reach error 429. If not, the number is too high.
2. A second network, such as mobile data, has its own limit. If not, the number is too low.

Until both pass on the deployed server, do not rely on the limit to stop clients that fake their address.

## Hosting on Render
[render.yaml](../render.yaml) describes the server for Render's free plan. Nothing runs until you create it there:

1. In the Render dashboard, choose **New > Blueprint** and this repository. Render reads `render.yaml` from the branch you pick.
2. When it is live, open `https://<its address>.onrender.com/api/health`. It should say `"status": "ok"`.
3. In GitHub, set the Actions variable `EMOTIS_API_URL` to that address without `/api/health`, and run **Deploy website** again.
4. Do the two checks under [rate limit](#rate-limit).

After that, every change to the backend on `development` is deployed once its GitHub tests pass. The free plan stops the
server after 15 minutes without visitors. The next visitor waits while it starts, and the website says so. Messages are
sent to Render's servers, so the website asks visitors to leave out private details.

## Limits
- Scores and margins are not probabilities.
- The model does not understand negation: "I'm not happy" is still predicted as joy. A rule spots that the deciding word is
  negated, sets the status to `uncertain` and adds `possible_negation`. It can miss cases or warn without need.
- The model has no neutral class. Many neutral messages come out as `uncertain`, but some, such as "ok", do not.
- The model ignores emoji.
- Bodies over about 2.4 MB, more than the largest valid batch needs, get error 413.
- There is no login, so anyone who can reach the server can use it. The rate limit does not stop many addresses at once.
- Message texts are never logged.
