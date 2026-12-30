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

Set up the database once, as described in the [backend README](backend/README.md#database). Then start the backend:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

Start the website in a second terminal, then open http://127.0.0.1:5173:

```powershell
npm --prefix frontend run dev
```

Create an account on the first visit. Accounts and saved results are kept in your own database.

## Put it online
[render.yaml](render.yaml) sets up the database, the backend and the website on Render. Follow the [deployment steps](docs/deployment.md). **Accounts have not been tested online yet.**

The website and the backend must share one address, or browsers may refuse the login cookie. GitHub Pages cannot do that, so https://25ad144-shelly.github.io/sms-emotion-analyzer/ will only show a link to the new address.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest backend/tests
.venv\Scripts\python.exe -m pytest experiments/v3
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

GitHub runs the same checks on every push and pull request.

## Results
The website uses **V2**: a linear SVM over words, word pairs and sequences of 3 to 5 characters (TF-IDF), trained on 80,000 messages.
The earlier **V1**, with words and word pairs from the 20,000-message dataset, is kept so that you can [go back to it](backend/README.md#models).

Both models on the same 10,000 test messages, which neither was trained on ([report](experiments/v2/comparison/comparison_report.md)):

| Model | Macro F1 | Accuracy |
|---|---|---|
| V2 | 0.964 | 0.970 |
| V1 | 0.949 | 0.957 |

V1 on its own, smaller dataset:

| Measured on | Macro F1 | Accuracy |
|---|---|---|
| Validation, 1,987 messages | 0.885 | 0.910 |
| Test, 2,000 messages, used once | 0.870 | 0.906 |
| 5-fold cross-validation | 0.878 ± 0.008 | 0.907 |

These numbers describe Twitter messages like the training data, **not SMS**.

## Limits
- V1 and V2 have no neutral option, so they always name one of the six emotions. Unclear answers are marked "Uncertain". The website, API and database are ready for a seventh, neutral, but [V3 has not been trained yet](experiments/v3/README.md).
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
| `models` | The trained models: V2 in `v2`, V1 beside it |
| `reports` | Results of the data checks, training and error analysis |
| `experiments` | [Model experiments](experiments/phase4/reports/phase4_interim_report.md), [uncertainty and negation](experiments/step2_uncertainty/reports/report.md), [emoji and informal text](experiments/step5_informal_text/reports/report.md), [V3 with neutral](experiments/v3/README.md) |
| `docs` | The [deployment steps](docs/deployment.md), the [plan for accounts](docs/auth_plan.md), the [improvement audit](docs/improvement_audit.md) and the screenshots |

## Data sources and licence
- **V1 training data:** the [`dair-ai/emotion`](https://huggingface.co/datasets/dair-ai/emotion) dataset (20,000 labelled Twitter messages), which its authors say is for educational and research purposes only.
- **V2 training data:** the [Emotions](https://www.kaggle.com/datasets/nelgiriyewithana/emotions) dataset (416,809 labelled Twitter messages), published on Kaggle by Nidula Elgiriyewithana. Kaggle lists its licence as "Other (specified in description)", but the description names no licence or original source (checked on 27 December 2026). It has the same number of rows and the same six emotions as the unsplit version of `dair-ai/emotion`, so it is probably a copy. We therefore treat it as for educational and research purposes only too. V2 uses a sample of 100,000 messages: 80,000 for training, 10,000 for validation and 10,000 for testing. The V2 dataset files are not in this repository.
- **Citation for both:** Saravia, E. et al. (2018). [CARER: Contextualized Affect Representations for Emotion Recognition](https://aclanthology.org/D18-1404/). *EMNLP*, 3687-3697.
- **SMS messages for evaluation:** the NUS SMS Corpus (CC BY 4.0). Details are in [SOURCE.md](experiments/phase4/sms/SOURCE.md). The messages are not in this repository.
- **This project's code:** no licence has been chosen yet, so all rights are reserved.
