"""Apply the acceptance rules of PROTOCOL.md to the cached runs.

Usage: python experiments/step5_informal_text/analyse.py          training folds and probes
       python experiments/step5_informal_text/analyse.py --final  adds the single validation check of what qualified
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from normalise import RULES, Known, emoji_emotions
from probes import CONTROLS, HELD_OUT, TARGET
from run import CACHE, TEXT_RULES, answer, conditions
from ml.evaluation.data_access import install_test_lock, load_split

install_test_lock()

import numpy as np  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.service import EmotionService  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER  # noqa: E402

HERE = Path(__file__).parent
SEEDS = (42, 43, 44)
OWN = {"ST0": "stretch_key", "ST1": "stretch_key", "ST2": "stretch_key", "SL1": "gdrop", "SL2": "gdrop"}
TEXT_CONDITIONS = ("clean", "stretch_key", "stretch_any", "stretch_light", "gdrop", "vowels", "listed")
SYSTEMS = ("BASE", *TEXT_RULES, "CHAR")
EMOJI_RULES = ("EM1", "EM2", "EM3")
rng = np.random.default_rng(0)


def f1s(conf: np.ndarray) -> np.ndarray:
    """Per-class F1 from confusion counts shaped (..., 6, 6), true class first."""
    hit = np.diagonal(conf, axis1=-2, axis2=-1)
    total = conf.sum(-1) + conf.sum(-2)
    return np.divide(2 * hit, total, out=np.zeros_like(hit, float), where=total > 0)


def confusion(y, pred, weights=None) -> np.ndarray:
    cell = np.zeros((len(y), 36), np.float32)
    cell[np.arange(len(y)), y * 6 + pred] = 1
    return (cell.sum(0) if weights is None else weights @ cell).reshape(-1, 6, 6)


def resamples(n: int) -> np.ndarray:
    return rng.multinomial(n, np.full(n, 1 / n), size=1000).astype(np.float32)


def text_results(runs) -> tuple[dict, dict]:
    table, gains = {}, {}
    y = runs[0]["y"].astype(int)
    for cond in TEXT_CONDITIONS:
        # gdrop and listed are judged only on rows they altered. The rows are the same in every repeat.
        rows = runs[0]["applies|" + cond].astype(bool) if cond in ("gdrop", "listed") else np.ones(len(y), bool)
        t, w = y[rows], resamples(rows.sum())
        point, boot = {}, {}
        for s in SYSTEMS:
            preds = [r[f"pred|{s}|{cond}"][rows].astype(int) for r in runs]
            confs = [r[f"conf|{s}|{cond}"][rows].astype(bool) for r in runs]
            per = np.mean([f1s(confusion(t, p))[0] for p in preds], 0)
            boot[s] = np.mean([f1s(confusion(t, p, w)).mean(-1) for p in preds], 0)
            point[s] = {"macro_f1": per.mean(), "per_emotion": dict(zip(EMOTION_ORDER, per)),
                        "accuracy": np.mean([(p == t).mean() for p in preds]), "answered": np.mean([c.mean() for c in confs]),
                        "error_when_confident": np.mean([(p != t)[c].mean() for p, c in zip(preds, confs)])}
        table[cond] = {"rows": int(rows.sum()), **point}
        for s in SYSTEMS[1:]:
            wins = 0
            for r in runs:
                for k in range(5):
                    m = rows & (r["fold"] == k)
                    score = [f1s(confusion(y[m], r[f"pred|{q}|{cond}"][m].astype(int))).mean() for q in (s, "BASE")]
                    wins += score[0] > score[1]
            gains[f"{s}|{cond}"] = {"gain": point[s]["macro_f1"] - point["BASE"]["macro_f1"],
                                    "ci95": np.percentile(boot[s] - boot["BASE"], [2.5, 97.5]).tolist(), "folds_won": wins}
    # Loss on altered rows compares with the same rows, unaltered.
    for cond in TEXT_CONDITIONS[1:]:
        rows = runs[0]["applies|" + cond].astype(bool) if cond in ("gdrop", "listed") else np.ones(len(y), bool)
        clean = np.mean([f1s(confusion(y[rows], r["pred|BASE|clean"][rows].astype(int))).mean() for r in runs])
        table[cond]["clean_macro_f1_same_rows"] = clean
        loss = clean - table[cond]["BASE"]["macro_f1"]
        for s in SYSTEMS[1:]:
            gains[f"{s}|{cond}"] |= {"loss": loss, "recovered": gains[f"{s}|{cond}"]["gain"] / loss}
    return table, gains


def natural(runs) -> dict:
    """Unaltered rows whose text a rule changes: the only real, labelled examples."""
    y = runs[0]["y"]
    out = {}
    for s in TEXT_RULES:
        n = [r[f"changed|{s}|clean"] == 1 for r in runs]
        right = [(r[f"pred|{s}|clean"] == y) & (r["pred|BASE|clean"] != y) for r in runs]
        wrong = [(r[f"pred|{s}|clean"] != y) & (r["pred|BASE|clean"] == y) for r in runs]
        out[s] = {"rows_changed": np.mean([v.sum() for v in n]), "became_right": np.mean([v.sum() for v in right]),
                  "became_wrong": np.mean([v.sum() for v in wrong])}
    return out


def emoji_results(runs) -> dict:
    y = runs[0]["y"]
    out = {"baseline_accuracy": float(np.mean([(r["pred|BASE|clean"] == y).mean() for r in runs]))}
    for s in ("BASE", *EMOJI_RULES):
        d = {}
        for cond in ("emoji_agree", "emoji_other"):
            p = [r[f"pred|{s}|{cond}"] for r in runs]
            c = [r[f"conf|{s}|{cond}"].astype(bool) for r in runs]
            d[cond] = {"accuracy": np.mean([(v == y).mean() for v in p]), "answered": np.mean([v.mean() for v in c]),
                       "confident_wrong": np.mean([((a != y) & b).mean() for a, b in zip(p, c)])}
        a, o, b = d["emoji_agree"]["accuracy"], d["emoji_other"]["accuracy"], out["baseline_accuracy"]
        d["break_even_agreement"] = None if a == o else float((b - o) / (a - o))
        # The agreement at which confident answers are as reliable as the baseline's.
        if s != "BASE":
            target = out["BASE"]["emoji_agree"]["confident_wrong"] / out["BASE"]["emoji_agree"]["answered"]
            grid = np.linspace(0, 1, 1001)
            wrong, given = (grid * d["emoji_agree"][k] + (1 - grid) * d["emoji_other"][k] for k in ("confident_wrong", "answered"))
            fine = grid[wrong <= target * given]
            d["break_even_trust"] = float(fine.min()) if len(fine) else None
        d["by_agreement"] = {}
        for q in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
            mix = {k: q * d["emoji_agree"][k] + (1 - q) * d["emoji_other"][k] for k in d["emoji_agree"]}
            d["by_agreement"][str(q)] = {"accuracy": mix["accuracy"], "answered": mix["answered"],
                                         "error_when_confident": mix["confident_wrong"] / mix["answered"]}
        out[s] = d
    return out


def probe_results() -> tuple[dict, list]:
    service = EmotionService(Settings(model="v1"))
    known = Known(service.model.vectorizer)
    say = lambda p: p["emotion"] if p["status"] == "confident" else "unsure"  # noqa: E731

    def ask(rule: str, text: str) -> str:
        plain = service.predict(text)
        if rule == "BASE":
            return say(plain)
        if rule not in EMOJI_RULES:
            return say(service.predict(RULES[rule](text, known)))
        found = emoji_emotions(text)
        if rule == "EM1" or (rule == "EM3" and say(plain) == "unsure"):
            return say(service.predict(RULES["EM1"](text, known)))
        return "unsure" if found and plain["emotion"] not in found else say(plain)

    systems = ("BASE", *TEXT_RULES, *EMOJI_RULES)
    rows = [{"group": g, "text": t, "wanted": sorted(w), **{s: ask(s, t) for s in systems}} for g, items in HELD_OUT.items() for t, w in items]

    def grade(s: str, r: dict) -> str:
        return "right" if r[s] in r["wanted"] else "unsure" if r[s] == "unsure" else "wrong"

    summary = {g: {s: {v: sum(grade(s, r) == v for r in rows if r["group"] == g) for v in ("right", "unsure", "wrong")} for s in systems}
               for g in HELD_OUT}
    rank = {"right": 2, "unsure": 1, "wrong": 0}
    worse = {s: [r["text"] for r in rows if r["group"] in CONTROLS and rank[grade(s, r)] < rank[grade("BASE", r)]] for s in systems[1:]}
    return {"groups": summary, "controls_made_worse": worse}, rows


def decide(table, gains, nat, emoji, probes) -> dict:
    out = {}
    clean_error = table["clean"]["BASE"]["error_when_confident"]

    def probe_ok(s: str) -> bool:
        g = probes["groups"][TARGET[s]]
        return (g[s]["right"] - g["BASE"]["right"]) / sum(g[s].values()) >= 0.25 and len(probes["controls_made_worse"][s]) <= 1

    for s in TEXT_RULES:
        own, clean = gains[f"{s}|{OWN[s]}"], gains[f"{s}|clean"]
        drops = [table["clean"]["BASE"]["per_emotion"][e] - table["clean"][s]["per_emotion"][e] for e in EMOTION_ORDER]
        checks = {"A_no_harm": clean["ci95"][0] > -0.002 and max(drops) <= 0.005,
                  "B_works": own["recovered"] >= 0.5 and own["ci95"][0] > 0,
                  "C_trust": table[OWN[s]][s]["error_when_confident"] <= clean_error + 0.01,
                  "D_probes": probe_ok(s), "E_real_examples": nat[s]["became_wrong"] <= nat[s]["became_right"]}
        out[s] = {**{k: bool(v) for k, v in checks.items()}, "decision": "qualifies" if all(checks.values()) else "rejected"}
    for s in EMOJI_RULES:
        q = emoji[s]["break_even_agreement"]
        checks = {"break_even_at_most_70": q is not None and q <= 0.7, "D_probes": probe_ok(s)}
        out[s] = {**{k: bool(v) for k, v in checks.items()}, "decision": "promising, unproven" if all(checks.values()) else "not promising"}
    return out


def validation(chosen: list[str]) -> dict:
    """The saved model on validation rows, once, for qualified rules only."""
    service = EmotionService(Settings(model="v1"))
    vec, clf = service.model.vectorizer, service.model.classifier
    texts, y = load_split("validation")
    known = Known(vec)
    out = {}
    for cond, altered in conditions(texts, y, vec, clf, np.random.default_rng(5)).items():
        if cond.startswith("emoji"):
            continue
        out[cond] = {"rows_altered": sum(a != b for a, b in zip(altered, texts))}
        for s in ("BASE", *chosen):
            p, c = answer(altered if s == "BASE" else [RULES[s](t, known) for t in altered], vec, clf)
            out[cond][s] = {"macro_f1": f1s(confusion(y, p)).mean(), "accuracy": (p == y).mean(), "answered": c.mean(),
                            "error_when_confident": (p != y)[c].mean()}
    return out


def main(final: bool) -> None:
    runs = [dict(np.load(CACHE / f"run_{s}.npz")) for s in SEEDS]
    table, gains = text_results(runs)
    nat, emoji = natural(runs), emoji_results(runs)
    probes, rows = probe_results()
    decisions = decide(table, gains, nat, emoji, probes)
    result = {"rows": len(runs[0]["y"]), "conditions": table, "gains": gains, "natural_examples": nat, "emoji": emoji,
              "probes": probes, "probe_rows": rows, "decisions": decisions}
    if final:
        result["validation"] = validation([s for s, d in decisions.items() if d["decision"] == "qualifies"])
    (HERE / "reports" / "results.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False, default=float), encoding="utf-8")

    for cond, t in table.items():
        print(f"\n{cond} ({t['rows']} rows, unaltered F1 {t.get('clean_macro_f1_same_rows', t['BASE']['macro_f1']):.4f})")
        for s in SYSTEMS:
            g = gains.get(f"{s}|{cond}")
            print(f"  {s:5} F1 {t[s]['macro_f1']:.4f} answered {t[s]['answered']:.1%} conf.err {t[s]['error_when_confident']:.2%}"
                  + (f"  gain {g['gain']:+.4f} [{g['ci95'][0]:+.4f}, {g['ci95'][1]:+.4f}] folds {g['folds_won']}/15 recovered {g.get('recovered', 0):.0%}" if g else ""))
    print("\nreal examples", {s: {k: round(v, 1) for k, v in d.items()} for s, d in nat.items()})
    for s in ("BASE", *EMOJI_RULES):
        d = emoji[s]
        print(s, {c: {k: round(v, 3) for k, v in d[c].items()} for c in ("emoji_agree", "emoji_other")}, "break-even", d["break_even_agreement"], "trust", d.get("break_even_trust"),
              {q: tuple(round(v, 3) for v in m.values()) for q, m in d["by_agreement"].items()})
    for g, d in probes["groups"].items():
        print(f"{g:30}", {s: "/".join(str(v) for v in c.values()) for s, c in d.items()})
    print("controls made worse", {k: v for k, v in probes["controls_made_worse"].items() if v})
    for s, d in decisions.items():
        print(s, d)
    if final:
        for c, d in result["validation"].items():
            print(c, {s: ({k: round(float(v), 4) for k, v in m.items()} if isinstance(m, dict) else m) for s, m in d.items()})


if __name__ == "__main__":
    main("--final" in sys.argv)
