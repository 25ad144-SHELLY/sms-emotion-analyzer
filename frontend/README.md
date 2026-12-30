# EMOTIS frontend

A web app for exploring the emotion in short English messages. It shows the answers of the EMOTIS backend; it makes no predictions of its own.

Everything except the welcome, login and signup pages needs an account.

| Page | What it does |
|---|---|
| Welcome, Log in, Create an account | What visitors see. There is no way to reset a forgotten password yet. |
| Home | A quick, playful start: type a message or tap an emotion, and a face reacts. Nothing tried here is saved. |
| Dashboard | Totals, each emotion's share and activity from your saved history, for any period, from single messages, batch files or both. Shows labelled sample data until you have some. |
| Analyzer | The main emotion in one message, how clear the result is, and the score of every emotion |
| Explain | How much each word raised or lowered a score, and a report to download with the message, the reasons and the times |
| Batch | Analyzes a CSV file of up to 5,000 rows, with progress, cancel, status filters, and downloads of the results and a summary |
| History | Results saved in your account, with search, filters and sorting |

## Run it
You need Node.js 24 and the backend's Python environment. Each command needs its own terminal.

Start the backend from the repository root:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

Start the frontend from this folder, then open http://127.0.0.1:5173:

```powershell
npm install
npm run dev
```

Requests to `/api` are forwarded to the backend. Set `EMOTIS_API_URL` first if it runs somewhere else, and allow that host name in the backend with `EMOTIS_ALLOWED_HOSTS`.

| Command | Purpose |
|---|---|
| `npm test` | Tests, with made-up messages and no backend |
| `npm run typecheck` and `npm run lint` | Type and code checks |
| `npm run build` | Production build in `dist/` |
| `npm run build:hosted` | The build for Render. It waits for a sleeping backend and shows the privacy note. |
| `npm run build:pages` | A build for GitHub Pages, under `/sms-emotion-analyzer/`. No longer published, because logging in cannot work there. |
| `npm run preview` | Serves that build at http://127.0.0.1:4173 |

To host it elsewhere, use `build:hosted`. The server must forward `/api` to the backend and return `index.html` for unknown paths.

## CSV files
- Save the file as UTF-8. In Excel, choose "CSV UTF-8".
- Columns may be separated by commas, semicolons, tabs or `|`.
- Empty messages, messages over 2,000 characters and rows with extra columns are skipped, and the page says why.
- The download keeps every original row and adds `emotis_` columns. Text that a spreadsheet could run as a formula gets an apostrophe in front.
- The summary is a page you can open or print. It holds totals and the reasons for skipped rows, but no messages.

## Privacy
- When the backend is hosted online, every page where messages are entered says that they are sent to a server and asks people to leave out private details.
- Messages go only to the backend, never into the page address or the browser's navigation history. After a reload, the Explain page therefore starts empty.
- The session is in a cookie that the page's code cannot read. Passwords are never stored in the browser.
- History is kept in your account on the backend, not in the browser: the latest 200 Analyzer messages, and names and totals for the latest 50 files. Messages from files are never saved. Other users cannot see it, but whoever runs the backend can.
- A message counts as sent once you choose Analyze. Choosing Clear before the answer arrives may not stop it from being saved.
- Older versions kept results in this browser's `localStorage`. If some are left, the History page offers to add them to your account or to delete them. It does neither by itself.
- A message is kept once. Analyzing it again replaces its older entry. A file is replaced only if its name and totals are the same.
- Saving is on by default. It can be turned off, and the history cleared, on the History page.

## Limits of the model
- V2 always picks one of six emotions, because it has no neutral option. The website shows neutral as a seventh as soon as the backend's `/api/health` lists it, and wherever saved results contain it.
- It ignores emoji and often misreads words like "not", so "not happy" can still give joy. The app marks such results "May be reversed".
- Scores and margins are not probabilities.

## If something goes wrong
| You see | Try |
|---|---|
| "Accounts aren’t available right now" | Start PostgreSQL and check the settings in `.env` |
| "This address isn’t allowed" | Add the website's address to `EMOTIS_ALLOWED_ORIGINS` |
| "Backend offline" | Start the backend, then choose "Check again" |
| "Model not loaded" | Check the backend log, then restart it |
| "The backend’s answer wasn’t understood" | Update the website and the backend to the same version, then restart both |
| "Port 5173 is already in use" | Close the other copy of the frontend |

## For developers
React, TypeScript, Vite, Tailwind CSS and Recharts.

| Folder | Contents |
|---|---|
| `src/api` | Backend calls, checks of the replies, and types that mirror `backend/app/schemas.py` |
| `src/lib` | CSV, history, totals and formatting, without any interface code |
| `src/hooks` | Login state, requests, batch runs, backend status and focus |
| `src/components`, `src/pages` | The interface |
| `tests` | Tests. `explain-replies.json` holds real backend replies to made-up messages. |

Keep to these rules:
- Never show scores or margins as percentages. Use `formatShare` only for parts of a number of messages.
- Use `trustOf` for the badge, so that a `possible_negation` warning always replaces "Confident".
- Take contributions only from `/api/explain`, and keep them adding up to the final score.
- Always show an emotion's name beside its colour.
- Label sample data, and never mix it with real results.
- Give every chart a table or visible values, and every page a `PageHeader`.
