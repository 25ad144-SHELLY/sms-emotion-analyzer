# EMOTIS frontend

A web app for exploring the emotion in short English messages. It shows the answers of the EMOTIS backend; it makes no predictions of its own.

| Page | What it does |
|---|---|
| Dashboard | Totals, emotions and recent activity from your history. Shows labelled sample data until you have some. |
| Analyzer | The main emotion in one message, how clear the result is, and all six scores |
| Explain | How much each word raised or lowered a score |
| Batch | Analyzes a CSV file of up to 5,000 rows, with progress, cancel and download |
| History | Earlier results, saved only in your browser |

## Run it
You need Node.js 24 and the backend's Python environment. Each command needs its own terminal.

Start the backend from the repository root:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend from this folder, then open http://127.0.0.1:5173:

```powershell
npm install
npm run dev
```

Requests to `/api` are forwarded to the backend. Set `EMOTIS_API_URL` first if it runs somewhere else.

| Command | Purpose |
|---|---|
| `npm test` | Tests, with made-up messages and no backend |
| `npm run typecheck` and `npm run lint` | Type and code checks |
| `npm run build` | Production build in `dist/` |
| `npm run preview` | Serves that build at http://127.0.0.1:4173 |

To host the build elsewhere, the server must forward `/api` to the backend and return `index.html` for unknown paths.

## CSV files
- Save the file as UTF-8. In Excel, choose "CSV UTF-8".
- Columns may be separated by commas, semicolons, tabs or `|`.
- Empty messages, messages over 2,000 characters and rows with extra columns are skipped, and the page says why.
- The download keeps every original row and adds `emotis_` columns. Text that a spreadsheet could run as a formula gets an apostrophe in front.

## Privacy
- Messages go only to the backend, never into the page address.
- History is readable text in this browser's `localStorage`: the latest 200 Analyzer messages, and names and totals for the latest 50 files. Messages from files are never saved.
- Saving is on by default. It can be turned off or cleared on the History page.

## Limits of the model
- It always picks one of six emotions, because it has no neutral option.
- It ignores emoji and words like "not", so "not happy" scores the same as "happy". The app marks such results "May be reversed".
- Scores and margins are not probabilities.

## If something goes wrong
| You see | Try |
|---|---|
| "Backend offline" | Start the backend, then choose "Check again" |
| "Model not loaded" | Check the backend log, then restart it |
| "Port 5173 is already in use" | Close the other copy of the frontend |

## For developers
React, TypeScript, Vite, Tailwind CSS and Recharts.

| Folder | Contents |
|---|---|
| `src/api` | Backend calls, and types that mirror `backend/app/schemas.py` |
| `src/lib` | CSV, history, totals and formatting, without any interface code |
| `src/hooks` | Requests, batch runs, backend status and focus |
| `src/components`, `src/pages` | The interface |
| `tests` | Tests. `explain-replies.json` holds real backend replies to made-up messages. |

Keep to these rules:
- Never show scores or margins as percentages.
- Use `trustOf` for the badge, so that a `possible_negation` warning always replaces "Confident".
- Take contributions only from `/api/explain`, and keep them adding up to the final score.
- Always show an emotion's name beside its colour.
- Label sample data, and never mix it with real results.
- Give every chart a table or visible values, and every page a `PageHeader`.
