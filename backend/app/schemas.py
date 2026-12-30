"""Request and response models. They also generate the documentation at /docs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal, get_args

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS

# V1 and V2 never answer "neutral", and their scores leave it out.
Emotion = Literal["sadness", "joy", "love", "anger", "fear", "surprise", "neutral"]
EMOTIONS: tuple[Emotion, ...] = get_args(Emotion)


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


def _check_email(value: str) -> str:
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise ValueError("must be a valid email address") from None  # the original text can repeat the input


def _check_name(value: str) -> str:
    value = " ".join(value.split())
    if not value or not value.isprintable():
        raise ValueError("must be a name without special control characters")
    return value


# Longer than any valid address, so that the length is checked before the more costly validation.
Email = Annotated[str, Field(max_length=320, examples=["sam@example.com"]), AfterValidator(_check_email)]


class SignupRequest(_Request):
    full_name: Annotated[str, Field(max_length=100), AfterValidator(_check_name)]
    email: Email
    password: str = Field(min_length=10, max_length=128, repr=False)


class LoginRequest(_Request):
    email: Email
    password: str = Field(min_length=1, max_length=128, repr=False)


class Account(BaseModel):
    """What the website may know about the person who is logged in. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    save_history: bool


class AccountChange(_Request):
    save_history: bool = Field(strict=True, description="Whether new results are saved.")


class EmotionTotal(_Request):
    count: int = Field(ge=0, le=1_000_000, strict=True)
    sure: int = Field(ge=0, strict=True, description="How many of them were confident.")

    @model_validator(mode="after")
    def _sure_is_part_of_count(self) -> EmotionTotal:
        if self.sure > self.count:
            raise ValueError("sure must not be larger than count")
        return self


class EmotionTotals(_Request):
    sadness: EmotionTotal
    joy: EmotionTotal
    love: EmotionTotal
    anger: EmotionTotal
    fear: EmotionTotal
    surprise: EmotionTotal
    # Not in totals from V1 and V2, or in those saved before there was a neutral emotion.
    neutral: EmotionTotal = EmotionTotal(count=0, sure=0)


class FileTotals(_Request):
    name: str = Field(min_length=1, max_length=255)
    skipped: int = Field(ge=0, le=1_000_000, strict=True)
    emotions: EmotionTotals

    def totals(self) -> dict[str, dict[str, int]]:
        """Without an empty neutral, so that the same file still equals an entry saved before neutral existed."""
        totals = self.emotions.model_dump()
        if totals["neutral"]["count"] == 0:
            del totals["neutral"]
        return totals


Past = Annotated[AwareDatetime, Field(ge=datetime(2000, 1, 1, tzinfo=UTC))]


class OldMessage(_Request):
    text: MessageText
    created_at: Past


class OldFile(FileTotals):
    created_at: Past


class HistoryImport(_Request):
    messages: list[OldMessage] = Field(max_length=200)
    files: list[OldFile] = Field(max_length=50)


class Imported(BaseModel):
    """How many entries were new and are now saved."""

    messages: int
    files: int


class Saved(BaseModel):
    saved: bool = Field(description="False when the user turned saving off.")


class SavedMessage(BaseModel):
    id: uuid.UUID
    created_at: datetime
    received_at: datetime | None = None
    analyzed_at: datetime | None = None
    text: str
    emotion: Emotion
    trust: Literal["confident", "uncertain", "negated"]
    margin: float


class SavedFile(BaseModel):
    id: uuid.UUID
    created_at: datetime
    name: str
    skipped: int
    emotions: EmotionTotals


class SavedHistory(BaseModel):
    saving: bool
    messages: list[SavedMessage]
    files: list[SavedFile]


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
    scores: dict[Emotion, float] = Field(description="SVM decision scores, for the emotions the model knows. Not probabilities.")
    received_at: datetime | None = Field(default=None, description="When the backend received the prediction request (UTC).")
    analyzed_at: datetime | None = Field(default=None, description="When the prediction finished (UTC).")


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
    emotions: list[Emotion] | None = Field(default=None, description="The emotions this model chooses from.")


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
