"""The website's hand-written types must describe exactly what the API returns."""

from __future__ import annotations

import json
import re
from datetime import datetime

import pytest

from backend.app import history, schemas
from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS, REPO_ROOT
from ml.evaluation.metrics import EMOTION_ORDER

EMOTIONS = list(schemas.EMOTIONS)
FRONTEND = REPO_ROOT / "frontend"
TYPES = (FRONTEND / "src" / "api" / "types.ts").read_text(encoding="utf-8")
REPLIES = json.loads((FRONTEND / "tests" / "explain-replies.json").read_text(encoding="utf-8"))

V1_REPLIES = json.loads((REPO_ROOT / "backend" / "tests" / "v1-replies.json").read_text(encoding="utf-8"))


def ts_type(schema: dict, defs: dict) -> str:
    """Write a JSON schema as the TypeScript type it should have in types.ts."""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        # These two are written inline on the website.
        if name == "Confidence":
            return "{ " + "; ".join(f"{k}: {v}" for k, v in fields(defs[name], defs).items()) + " }"
        return f"(Prediction & {{ {'index: number'} }})" if name == "BatchItem" else name
    if "anyOf" in schema:
        return " | ".join(ts_type(s, defs) for s in schema["anyOf"])
    if "const" in schema or "enum" in schema:
        values = schema.get("enum", [schema.get("const")])
        if values == EMOTIONS:
            return "Emotion"
        return " | ".join(f"'{v}'" if isinstance(v, str) else str(v).lower() for v in values)
    if schema["type"] == "array":
        item = ts_type(schema["items"], defs)
        return f"({item})[]" if " | " in item else f"{item}[]"
    if schema["type"] == "object":
        assert schema["propertyNames"]["enum"] == EMOTIONS
        assert ts_type(schema["additionalProperties"], defs) == "number"
        return "Scores"
    return {"integer": "number"}.get(schema["type"], schema["type"])


def fields(schema: dict, defs: dict) -> dict[str, str]:
    return {name: ts_type(s, defs) for name, s in schema["properties"].items()}


def interface(name: str) -> dict[str, str]:
    """Read an interface from types.ts, including what it extends."""
    parent, body = re.search(rf"export interface {name}(?: extends (\w+))? \{{\n(.*?)\n\}}", TYPES, re.DOTALL).groups()
    own = dict(line.strip().split(": ", 1) for line in body.splitlines())
    return (interface(parent) if parent else {}) | own


@pytest.mark.parametrize("name", ["Prediction", "BatchResponse", "Explanation", "Term", "MessagePart", "Health", "Account", "SavedMessage",
                                  "SavedFile", "SavedHistory", "EmotionTotal", "EmotionTotals", "Imported"])
def test_website_types_match_the_api(name):
    schema = getattr(schemas, name).model_json_schema(mode="serialization")
    assert interface(name) == fields(schema, schema.get("$defs", {}))


def test_batch_items_are_predictions_with_an_index():
    assert set(schemas.BatchItem.model_fields) - set(schemas.Prediction.model_fields) == {"index"}


def test_website_uses_the_same_emotions_and_limits():
    def listed(name):
        return re.findall(r"'(\w+)'", re.search(rf"\b{name} = \[(.*?)\]", TYPES).group(1))
    assert listed("SIX_EMOTIONS") == EMOTION_ORDER
    assert "EMOTIONS = [...SIX_EMOTIONS, 'neutral'] as const" in TYPES
    assert [*listed("SIX_EMOTIONS"), "neutral"] == EMOTIONS
    assert f"MAX_TEXT_CHARS = {MAX_TEXT_CHARS}\n" in TYPES
    assert f"MAX_BATCH = {MAX_BATCH}\n" in TYPES


@pytest.mark.parametrize("name", REPLIES)
def test_stored_website_replies_are_still_what_the_api_returns(client, name):
    stored = REPLIES[name]
    text = "".join(part["text"] for part in stored["message_parts"])
    now = client.post("/api/explain", json={"text": text, "top_n": None}).json()
    assert datetime.fromisoformat(now["received_at"]) <= datetime.fromisoformat(now["analyzed_at"])
    without_times = {k: v for k, v in now.items() if k not in ("received_at", "analyzed_at")}
    assert approximately(without_times) == approximately(stored)


@pytest.mark.parametrize("name", V1_REPLIES)
def test_v1_still_gives_the_answers_it_gave_before_v2(service_v1, name):
    """V1's real replies, saved before V2 was added."""
    text = "".join(part["text"] for part in V1_REPLIES[name]["message_parts"])
    assert approximately(service_v1.explain(text, None)) == approximately(V1_REPLIES[name])


def approximately(value):
    """Round floats, which can differ in the last digits between computers."""
    if isinstance(value, dict):
        return {k: approximately(v) for k, v in value.items()}
    if isinstance(value, list):
        return [approximately(v) for v in value]
    return round(value, 9) + 0.0 if isinstance(value, float) else value


@pytest.mark.parametrize(("text", "reasons"), [
    ("I'm happy", []),
    ("Thank you.", ["low_margin"]),
    ("I can\u2019t be happy", ["possible_negation"]),
    ("asdfgh qwerty", ["no_known_words", "low_margin"]),
])
def test_every_endpoint_gives_the_same_answer_and_reasons(client, text, reasons):
    single = client.post("/api/predict", json={"text": text}).json()
    batch = client.post("/api/batch-predict", json={"texts": [text]}).json()["results"][0]
    explained = client.post("/api/explain", json={"text": text}).json()
    core = lambda d: {k: v for k, v in d.items() if k not in ("received_at", "analyzed_at")}  # noqa: E731
    assert single["uncertainty_reasons"] == reasons
    assert single["status"] == ("uncertain" if reasons else "confident")
    assert single["received_at"] is not None and single["analyzed_at"] is not None
    assert single["received_at"] <= single["analyzed_at"]
    assert batch["received_at"] is not None and batch["analyzed_at"] is not None
    assert batch["received_at"] <= batch["analyzed_at"]
    assert core(batch) == {"index": 0, **core(single)}
    assert {k: explained[k] for k in core(single)} == core(single)
    assert "".join(part["text"] for part in explained["message_parts"]) == text


def test_home_page_examples_show_the_emotion_they_promise(service):
    source = (FRONTEND / "src" / "lib" / "homeExamples.ts").read_text(encoding="utf-8")
    examples = {name: a or b for name, a, b in re.findall(r"""^  (\w+): (?:'(.*)'|"(.*)"),$""", source, re.MULTILINE)}
    assert set(examples) == set(EMOTIONS)
    for emotion, text in examples.items():
        if emotion not in service.emotions:  # the website does not offer it while this model is in use
            continue
        result = service.predict(text)
        assert (result["emotion"], result["status"]) == (emotion, "confident"), text
    tricky = re.search(r'TRICKY_EXAMPLE = "(.*)"', source).group(1)
    assert service.predict(tricky)["uncertainty_reasons"] == ["possible_negation"]


def test_website_uses_the_same_account_limits():
    source = (FRONTEND / "src" / "lib" / "account.ts").read_text(encoding="utf-8")
    fields = schemas.SignupRequest.model_json_schema()["properties"]
    assert f"MIN_PASSWORD = {fields['password']['minLength']}\n" in source
    assert f"MAX_PASSWORD = {fields['password']['maxLength']}\n" in source
    assert f"MAX_NAME = {fields['full_name']['maxLength']}\n" in source


def test_website_names_the_same_history_limits():
    source = (FRONTEND / "src" / "lib" / "history.ts").read_text(encoding="utf-8")
    assert f"MAX_MESSAGES = {history.MAX_MESSAGES}\n" in source
    assert f"MAX_FILES = {history.MAX_FILES}\n" in source
