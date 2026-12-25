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

Messages can have up to 2,000 characters. Errors look like `{"error": {"code": "...", "message": "..."}}`.

## Settings
| Variable | Default | Meaning |
|---|---|---|
| `EMOTIS_MARGIN_THRESHOLD` | `0.648` | Margins below this are `uncertain`. Provisional: chosen on training data, not SMS |
| `EMOTIS_ALLOWED_ORIGINS` | none | Comma-separated browser origins, such as `http://localhost:5173` |

## Limits
- Scores and margins are not probabilities.
- The model has no neutral class, ignores emoji and does not understand negation. "I'm not happy" is predicted as joy;
  the response only adds a `possible_negation` warning.
- There is no login, rate limit or request size limit, so keep the server on `127.0.0.1`.
- Message texts are never logged.
