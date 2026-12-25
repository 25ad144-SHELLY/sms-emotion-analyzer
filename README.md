# EMOTIS: SMS Emotion Analyzer

EMOTIS finds the main emotion in a short English message: sadness, joy, love, anger, fear or surprise. It shows how clear the answer is and which words led to it.

**Accuracy on real SMS has not been measured yet.** The model learned from Twitter messages. See [Results](#results) and [Limits](#limits).

![The Home page, where a face reacts to your message](docs/images/home.png)

| Explain | Dashboard (sample data) | Analyzer | Batch |
|---|---|---|---|
| ![Explain](docs/images/explain.png) | ![Dashboard](docs/images/dashboard.png) | ![Analyzer](docs/images/analyzer.png) | ![Batch](docs/images/batch.png) |

## Run it
You need Python 3.12 and Node.js 24. The commands are for PowerShell on Windows.

Set up once, from the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
```

Start the backend:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the website in a second terminal, then open http://127.0.0.1:5173:

```powershell
npm --prefix frontend run dev
```

Keep the backend on your own computer: it has no login.

## GitHub Pages
[deploy-pages.yml](.github/workflows/deploy-pages.yml) tests, builds and publishes the website from the `development` branch to https://25ad144-shelly.github.io/sms-emotion-analyzer/. In the repository settings, **Pages > Source** must be **GitHub Actions**.

GitHub Pages only serves files, so it cannot run the Python backend. Without one, the site opens but cannot analyze messages, and it says so. To connect one:

1. Host the backend with HTTPS. [render.yaml](render.yaml) does this on Render; see [the steps](backend/README.md#hosting-on-render). Elsewhere, set `EMOTIS_ALLOWED_ORIGINS` to `https://25ad144-shelly.github.io` and `EMOTIS_ALLOWED_HOSTS` to the backend's own host name. Start it as described under [rate limit](backend/README.md#rate-limit).
2. In the repository settings, under **Secrets and variables > Actions > Variables**, add `EMOTIS_API_URL` with the backend's address.
3. Run the workflow again.

Before you do, read the [backend's limits](backend/README.md#limits): it has no login, and visitors' messages would go to that server.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest backend/tests
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

GitHub runs the same checks on every push and pull request.

## Results
The model is a linear SVM over words and word pairs (TF-IDF).

| Measured on | Macro F1 | Accuracy |
|---|---|---|
| Validation, 1,987 messages | 0.885 | 0.910 |
| Test, 2,000 messages, used once | 0.870 | 0.906 |
| 5-fold cross-validation | 0.878 ± 0.008 | 0.907 |

These numbers describe text like the training data, **not SMS**.

## Limits
- The model has no neutral option, so it always names one of the six emotions. Unclear answers are marked "Uncertain".
- It does not understand negation. "I'm not happy" still gives joy, but a rule marks it "May be reversed". The rule can miss cases.
- It ignores emoji and does not know most slang.
- Scores and margins are not probabilities.

## Still to do: SMS evaluation
600 real messages (200 for development, 400 locked) are ready for two people to label independently.

1. Both follow the [labelling guide](experiments/phase4/sms/LABELLING_GUIDE.md) and save their sheet as CSV.
2. Run `.venv\Scripts\python.exe experiments\phase4\sms\merge_labels.py` and settle the disagreements it lists.
3. Choose the uncertainty threshold on the 200 messages, then evaluate once on the locked 400.

## Rules for the test data
The single planned test evaluation is spent. Do not open `ml/data/raw/test.csv`, `ml/data/processed/test_clean.csv`, or the reports that quote test messages (`conflicting_labels.csv`, `cross_split_overlap.csv`, `duplicate_records.csv`) to make decisions about the model. The evaluation code blocks accidental use, but cannot stop deliberate use.

## What is where
| Folder | Contents |
|---|---|
| [`backend`](backend/README.md) | The API |
| [`frontend`](frontend/README.md) | The website, including what it stores in the browser |
| `ml` | Data, cleaning, training, evaluation and explanations |
| `models` | The trained models |
| `reports` | Results of the data checks, training and error analysis |
| `experiments` | [Model experiments](experiments/phase4/reports/phase4_interim_report.md), [uncertainty and negation](experiments/step2_uncertainty/reports/report.md), [emoji and informal text](experiments/step5_informal_text/reports/report.md) |
| `docs` | The [improvement audit](docs/improvement_audit.md) and the screenshots |

## Data sources and licence
- **Training data:** the [`dair-ai/emotion`](https://huggingface.co/datasets/dair-ai/emotion) dataset, which its authors say is for educational and research purposes only. Please cite Saravia, E. et al. (2018). [CARER: Contextualized Affect Representations for Emotion Recognition](https://aclanthology.org/D18-1404/). *EMNLP*, 3687-3697.
- **SMS messages for evaluation:** the NUS SMS Corpus (CC BY 4.0). Details are in [SOURCE.md](experiments/phase4/sms/SOURCE.md). The messages are not in this repository.
- **This project's code:** no licence has been chosen yet, so all rights are reserved.
