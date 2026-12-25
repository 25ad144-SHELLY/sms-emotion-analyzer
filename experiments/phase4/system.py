"""Emoji map, negation rule and abstention wrapped around an unchanged linear model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from features import map_emoji
from ml.evaluation.error_analysis import negated_deciding_word
from ml.explainability.explain import explain
from ml.preprocessing.preprocess import clean_text

UNSURE = "unsure"


@dataclass
class EmotionSystem:
    vectorizer: Any
    classifier: Any
    use_emoji: bool = True
    negation_rule: bool = True
    margin_threshold: float = 0.0  # 0 disables margin abstention
    abstain_without_evidence: bool = True

    def predict(self, sms: str) -> dict[str, Any]:
        text, uncertain = clean_text(sms)[0], []
        if self.use_emoji:
            text, uncertain = map_emoji(text)
        e = explain(text, self.vectorizer, self.classifier, raw_sms=False)
        reasons = []
        if self.abstain_without_evidence and not e["terms"]:
            reasons.append("no known words")
        if self.negation_rule and (word := negated_deciding_word(text, e)):
            reasons.append(f"deciding word is negated: {word}")
        if e["margin"] < self.margin_threshold:
            reasons.append("low margin")
        return {
            "emotion": UNSURE if reasons else e["predicted"],
            "best_guess": e["predicted"],
            "margin": e["margin"],
            "reasons": reasons,
            "ambiguous_emoji": uncertain,
            "model_input": text,
            "explanation": e,
        }
