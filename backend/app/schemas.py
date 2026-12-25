"""Request and response models. They also generate the documentation at /docs."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS

Emotion = Literal["sadness", "joy", "love", "anger", "fear", "surprise"]


def _check_text(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


MessageText = Annotated[str, Field(max_length=MAX_TEXT_CHARS), AfterValidator(_check_text)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PredictRequest(_Request):
    text: MessageText = Field(description="One message.", examples=["I'm happy"])


class BatchRequest(_Request):
    texts: list[MessageText] = Field(
        min_length=1, max_length=MAX_BATCH, description="One invalid message rejects the whole batch.",
        examples=[["I'm happy", "asdfgh qwerty"]],
    )


class ExplainRequest(PredictRequest):
    top_n: int | None = Field(
        default=10, ge=1, strict=True, description="How many terms to return, strongest first. null returns all."
    )


class Confidence(BaseModel):
    margin: float = Field(description="Winning score minus runner-up score. Not a probability.")
    threshold: float = Field(description="Margins below this are uncertain. Provisional: not yet set on SMS data.")
    is_probability: Literal[False] = False


class Prediction(BaseModel):
    emotion: Emotion = Field(description="Best guess, given even when the status is uncertain.")
    runner_up: Emotion
    status: Literal["confident", "uncertain"]
    uncertainty_reasons: list[Literal["no_known_words", "low_margin", "possible_negation"]] = Field(
        description="Empty when the status is confident."
    )
    warnings: list[Literal["possible_negation"]] = Field(
        description="possible_negation: the deciding word seems negated, which the model cannot see. "
        "Also listed in uncertainty_reasons."
    )
    confidence: Confidence
    scores: dict[Emotion, float] = Field(description="SVM decision scores. Not probabilities.")


class BatchItem(Prediction):
    index: int = Field(description="Position in the request, from 0.")


class BatchResponse(BaseModel):
    count: int
    results: list[BatchItem]


class Term(BaseModel):
    term: str
    tfidf: float
    contributions: dict[Emotion, float] = Field(description="TF-IDF value x coefficient, for each emotion.")


class MessagePart(BaseModel):
    text: str
    terms: list[str] = Field(description="Every term this part belongs to, shown or not. Empty if the model did not use it.")


class Explanation(Prediction):
    model_config = ConfigDict(protected_namespaces=())

    model_input: str = Field(description="The message after cleaning.")
    message_parts: list[MessagePart] = Field(
        description="The message as it was sent, split into parts that join back into it exactly."
    )
    intercepts: dict[Emotion, float]
    terms: list[Term] = Field(description="Ordered by effect on the winner compared with the runner-up.")
    omitted_terms: int
    omitted_contributions: dict[Emotion, float] = Field(
        description="Sum over terms not shown. Intercept + terms + this equals the score."
    )
    unknown_tokens: list[str] = Field(description="Words the model has never seen.")


class Health(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    status: Literal["ok", "unavailable"]
    model_loaded: bool
    model: str | None = None
    features: int | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
