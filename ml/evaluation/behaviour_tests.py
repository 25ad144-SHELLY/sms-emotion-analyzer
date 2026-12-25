"""Handwritten behaviour checks for the frozen model.

These probe specific abilities. They are NOT a representative sample of SMS
messages, and their pass rate must not be quoted as model performance.

A few cases repeat probes from the Phase 3 planning audit, so their outcome was
already known. No case or expectation was changed after this suite was run.

Pass rules, fixed before running:
- ``expect``: passes if the prediction is one of the listed emotions.
- ``abstain``: the six labels contain no right answer, so the best available
  behaviour is a low-margin prediction. Passes if margin < LOW_MARGIN.
"""

from __future__ import annotations

from typing import Any

from ml.evaluation.error_analysis import LOW_MARGIN
from ml.explainability.explain import explain

ABSTAIN = "abstain"

CASES: list[tuple[str, str, tuple[str, ...] | str]] = [
    ("negation", "I'm not happy", ("sadness", "anger")),
    ("negation", "I am not happy with how you treated me", ("sadness", "anger")),
    ("negation", "I don't feel loved anymore", ("sadness",)),
    ("negation", "I'm not scared anymore, I feel great", ("joy",)),
    ("negation", "I am not angry with you, I'm glad you called", ("joy", "love")),
    ("negation", "I never feel excited about anything these days", ("sadness",)),
    ("negation", "It was not a pleasant evening", ("sadness", "anger")),
    ("negation", "I can't say I'm satisfied with the service", ("sadness", "anger")),
    ("slang", "omg im so hyped for tonight", ("joy", "surprise")),
    ("slang", "ngl that was lit, best night ever", ("joy",)),
    ("slang", "im so pissed off rn", ("anger",)),
    ("slang", "wtf dude u ditched me again", ("anger", "sadness")),
    ("slang", "luv u loads babe xoxo", ("love",)),
    ("slang", "feelin kinda down today tbh", ("sadness",)),
    ("slang", "im freaking out about the exam lol", ("fear",)),
    ("slang", "no way!! u got the job?!", ("surprise", "joy")),
    ("emoji", "😢😢😢", ("sadness",)),
    ("emoji", "😡", ("anger",)),
    ("emoji", "❤️❤️", ("love",)),
    ("emoji", "😱😱", ("fear", "surprise")),
    ("emoji", "He left this morning 😭💔", ("sadness",)),
    ("emoji", "We won the match 🎉😄", ("joy",)),
    ("emoji", "Great, another delay 😡", ("anger",)),
    ("emoji", "Look what they gave me 😲", ("surprise",)),
    ("neutral", "Meeting moved to 5pm tomorrow", ABSTAIN),
    ("neutral", "Your OTP is 482913. Do not share it.", ABSTAIN),
    ("neutral", "ok", ABSTAIN),
    ("neutral", "I'm at the bus stop", ABSTAIN),
    ("neutral", "Please send me the address", ABSTAIN),
    ("neutral", "Your parcel will arrive between 2 and 4", ABSTAIN),
    ("neutral", "Can you pick up milk on the way home?", ABSTAIN),
    ("neutral", "The invoice is attached", ABSTAIN),
    ("unknown_vocabulary", "asdfgh qwerty zxcvb", ABSTAIN),
    ("unknown_vocabulary", "brb gtg ttyl", ABSTAIN),
    ("unknown_vocabulary", "Bahut khushi hui yaar", ABSTAIN),
    ("unknown_vocabulary", "Estoy muy triste hoy", ABSTAIN),
    ("unknown_vocabulary", "K8 thx cya l8r", ABSTAIN),
    ("unknown_vocabulary", "7349 1182 5560", ABSTAIN),
]


def run_cases(vectorizer: Any, classifier: Any) -> dict[str, Any]:
    results = []
    for category, text, expected in CASES:
        e = explain(text, vectorizer, classifier, raw_sms=True)
        ok = e["margin"] < LOW_MARGIN if expected == ABSTAIN else e["predicted"] in expected
        results.append({
            "category": category,
            "text": text,
            "expected": "low margin" if expected == ABSTAIN else " / ".join(expected),
            "predicted": e["predicted"],
            "margin": e["margin"],
            "n_active_features": e["n_active_features"],
            "terms_seen": [t["term"] for t in e["terms"]],
            "passed": bool(ok),
        })
    categories = list(dict.fromkeys(c for c, _, _ in CASES))
    return {
        "disclaimer": "Handwritten probes, not a representative performance benchmark.",
        "by_category": {
            c: {
                "passed": sum(r["passed"] for r in results if r["category"] == c),
                "total": sum(r["category"] == c for r in results),
            } for c in categories
        },
        "cases": results,
    }
