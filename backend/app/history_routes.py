"""The logged-in user's history. No endpoint accepts a user id."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from backend.app.accounts import CurrentUser
from backend.app.auth_routes import FORGED, TOO_MANY, UNAVAILABLE, described
from backend.app.history import UserHistory
from backend.app.models import BatchRecord, SavedPrediction
from backend.app.routes import Service
from backend.app.schemas import FileTotals, HistoryImport, Imported, Saved, SavedHistory
from backend.app.security import refuse_forged

NO_LOGIN = "Not logged in"
router = APIRouter(prefix="/api/history", tags=["history"])
FORGERY_CHECK = [Depends(refuse_forged)]
CHANGES = described(_401=NO_LOGIN, _403=FORGED, _503=UNAVAILABLE)


@router.get("", response_model=SavedHistory, responses=described(_401=NO_LOGIN, _503=UNAVAILABLE))
def read(user: CurrentUser, history: UserHistory) -> Any:
    """Everything saved for this user, newest first."""
    messages, files = history.read()
    return {
        "saving": user.save_history,
        "messages": [{"id": m.id, "created_at": m.created_at, "received_at": m.received_at, "analyzed_at": m.analyzed_at,
                      "text": m.message, "emotion": m.predicted_emotion, "trust": m.confidence_status,
                      "margin": m.margin} for m in messages],
        "files": [{"id": f.id, "created_at": f.created_at, "name": f.filename, "skipped": f.skipped_count,
                   "emotions": f.emotion_summary} for f in files],
    }


@router.post("/files", response_model=Saved, dependencies=FORGERY_CHECK, responses=CHANGES | described(_422="Invalid input"))
def add_file(body: FileTotals, history: UserHistory) -> Any:
    """Save the name and totals of an analyzed file. Its messages are not accepted."""
    return {"saved": history.add_file(body.name, body.skipped, body.totals())}


@router.post("/import", response_model=Imported, dependencies=FORGERY_CHECK,
             responses=CHANGES | described(_422="Invalid input", _429=TOO_MANY))
def bring_in(body: HistoryImport, history: UserHistory, service: Service) -> Any:
    """Add the history an older version kept in the browser. The messages are analyzed again rather than trusted."""
    messages, files = history.bring_in(
        [(m.text, m.created_at, service.predict(m.text)) for m in body.messages],
        [(f.name, f.skipped, f.totals(), f.created_at) for f in body.files])
    return {"messages": messages, "files": files}


@router.delete("", status_code=204, dependencies=FORGERY_CHECK, responses=CHANGES)
def clear(history: UserHistory) -> None:
    """Delete all of this user's messages and files."""
    history.clear()


@router.delete("/messages/{item_id}", status_code=204, dependencies=FORGERY_CHECK,
               responses=CHANGES | described(_404="Not in this user's history"))
def remove_message(item_id: str, history: UserHistory) -> None:
    history.remove(SavedPrediction, item_id)


@router.delete("/files/{item_id}", status_code=204, dependencies=FORGERY_CHECK,
               responses=CHANGES | described(_404="Not in this user's history"))
def remove_file(item_id: str, history: UserHistory) -> None:
    history.remove(BatchRecord, item_id)
