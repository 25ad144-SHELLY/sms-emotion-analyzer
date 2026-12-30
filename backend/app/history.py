"""One user's saved messages and files.

Every query here goes through ``_mine``, which limits it to the logged-in user. The rules are the ones the website had
when it kept the history in the browser: a repeated message or file replaces its older entry, and only the latest stay.
"""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from backend.app.accounts import CurrentUser, Database
from backend.app.errors import ApiError
from backend.app.models import BatchRecord, SavedPrediction, User

MAX_MESSAGES = 200
MAX_FILES = 50
Item = type[SavedPrediction] | type[BatchRecord]
LIMITS: dict[Item, int] = {SavedPrediction: MAX_MESSAGES, BatchRecord: MAX_FILES}
_SPACES = "".join(c for c in map(chr, range(sys.maxunicode + 1)) if c.isspace())


def trust_of(prediction: dict[str, Any]) -> str:
    """Same as trustOf in the website: "negated" only if that is the one reason for doubt."""
    if any(reason != "possible_negation" for reason in prediction["uncertainty_reasons"]):
        return "uncertain"
    return "negated" if prediction["warnings"] else prediction["status"]


def storable(text: str) -> str:
    """PostgreSQL cannot store the NUL character."""
    return text.replace("\x00", "\ufffd")


class History:
    def __init__(self, database: Session, user_id: uuid.UUID) -> None:
        self._database, self._user_id = database, user_id

    def _mine(self, query: Any, model: Item) -> Any:
        return query.where(model.user_id == self._user_id)

    def _newest(self, model: Item) -> Select[Any]:
        return self._mine(select(model), model).order_by(model.created_at.desc(), model.id).limit(LIMITS[model])

    def _lock(self) -> bool:
        """Let one change at a time through for this user. Returns whether new results are to be saved."""
        saving = self._database.scalar(select(User.save_history).where(User.id == self._user_id).with_for_update())
        if saving is None:
            raise ApiError(401, "not_authenticated", "Please log in.")
        return saving

    def _forget_old(self) -> None:
        for model, limit in LIMITS.items():
            old = self._mine(select(model.id), model).order_by(model.created_at.desc(), model.id).offset(limit)
            self._database.execute(self._mine(delete(model), model).where(model.id.in_(old)))

    def _message(self, text: str, prediction: dict[str, Any], at: Any,
                 received_at: datetime | None = None, analyzed_at: datetime | None = None) -> SavedPrediction:
        return SavedPrediction(
            user_id=self._user_id, message=storable(text), predicted_emotion=prediction["emotion"],
            confidence_status=trust_of(prediction), margin=prediction["confidence"]["margin"], created_at=at,
            received_at=received_at, analyzed_at=analyzed_at)

    def _file(self, name: str, skipped: int, emotions: dict[str, dict[str, int]], at: Any) -> BatchRecord:
        total = sum(e["count"] for e in emotions.values())
        return BatchRecord(
            user_id=self._user_id, filename=storable(name), total_messages=total, emotion_summary=emotions,
            uncertain_count=total - sum(e["sure"] for e in emotions.values()), skipped_count=skipped, created_at=at)

    def read(self) -> tuple[list[SavedPrediction], list[BatchRecord]]:
        """Newest first."""
        return (list(self._database.scalars(self._newest(SavedPrediction))),
                list(self._database.scalars(self._newest(BatchRecord))))

    def add_message(self, text: str, prediction: dict[str, Any], *,
                    received_at: datetime | None = None, analyzed_at: datetime | None = None) -> bool:
        """Save one result, unless the user turned saving off."""
        saving = self._lock()
        if saving:
            same = func.btrim(SavedPrediction.message, _SPACES) == storable(text).strip()
            self._database.execute(self._mine(delete(SavedPrediction), SavedPrediction).where(same))
            # The clock, not now(): that is when the transaction began, before waiting for the lock.
            self._database.add(self._message(text, prediction, func.clock_timestamp(),
                                             received_at=received_at, analyzed_at=analyzed_at))
            self._database.flush()
            self._forget_old()
        self._database.commit()
        return saving

    def add_file(self, name: str, skipped: int, emotions: dict[str, dict[str, int]]) -> bool:
        """Save one file's totals, unless the user turned saving off."""
        saving = self._lock()
        if saving:
            self._database.execute(self._mine(delete(BatchRecord), BatchRecord).where(
                BatchRecord.filename == storable(name), BatchRecord.skipped_count == skipped,
                BatchRecord.emotion_summary == emotions))
            self._database.add(self._file(name, skipped, emotions, func.clock_timestamp()))
            self._database.flush()
            self._forget_old()
        self._database.commit()
        return saving

    def bring_in(self, messages: list[tuple[str, datetime, dict[str, Any]]],
                 files: list[tuple[str, int, dict[str, dict[str, int]], datetime]]) -> tuple[int, int]:
        """Add an older history. What is already saved wins, so doing it twice changes nothing."""
        self._lock()
        now = datetime.now(UTC)
        saved_messages, saved_files = self.read()
        texts = {m.message.strip() for m in saved_messages}
        totals = [(f.filename, f.skipped_count, f.emotion_summary) for f in saved_files]
        new: list[SavedPrediction | BatchRecord] = []
        for text, at, prediction in sorted(messages, key=lambda m: m[1], reverse=True):
            if (key := storable(text).strip()) not in texts:
                texts.add(key)
                new.append(self._message(text, prediction, min(at, now)))
        for name, skipped, emotions, at in sorted(files, key=lambda f: f[3], reverse=True):
            if (total := (storable(name), skipped, emotions)) not in totals:
                totals.append(total)
                new.append(self._file(name, skipped, emotions, min(at, now)))
        self._database.add_all(new)
        self._database.flush()
        self._forget_old()
        kept = [self._database.scalar(self._mine(select(func.count()), model).where(
            model.id.in_([n.id for n in new if isinstance(n, model)]))) for model in LIMITS]
        self._database.commit()
        return kept[0], kept[1]

    def remove(self, model: Item, item_id: str) -> None:
        """Someone else's id gives the same answer as one that does not exist."""
        try:
            removed = self._database.execute(self._mine(delete(model), model).where(model.id == uuid.UUID(item_id))).rowcount
        except ValueError:
            removed = 0
        if not removed:
            raise ApiError(404, "not_found", "This entry is not in your history.")
        self._database.commit()

    def clear(self) -> None:
        self._lock()
        for model in LIMITS:
            self._database.execute(self._mine(delete(model), model))
        self._database.commit()


def user_history(user: CurrentUser, database: Database) -> History:
    return History(database, user.id)


UserHistory = Annotated[History, Depends(user_history)]
