"""Predictions and the health check."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.app.accounts import current_user
from backend.app.history import UserHistory
from backend.app.schemas import (
    BatchRequest, BatchResponse, ErrorResponse, Explanation, ExplainRequest, Health, Prediction, PredictRequest,
)
from backend.app.security import refuse_forged
from backend.app.service import EmotionService

logger = logging.getLogger("emotis")


def get_service(request: Request) -> EmotionService:
    if request.app.state.service is None:
        raise HTTPException(503, "The model is not loaded.")
    return request.app.state.service


Service = Annotated[EmotionService, Depends(get_service)]
ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse, "description": "Not logged in"},
    403: {"model": ErrorResponse, "description": "The Origin is not allowed or the X-EMOTIS-Request header is missing"},
    413: {"model": ErrorResponse, "description": "The body is too large"},
    422: {"model": ErrorResponse, "description": "Invalid input"},
    429: {"model": ErrorResponse, "description": "Too many requests; Retry-After says how many seconds to wait"},
    500: {"model": ErrorResponse, "description": "Unexpected error"},
    503: {"model": ErrorResponse, "description": "The model or the accounts are not available"},
}
router = APIRouter(prefix="/api")
LOGGED_IN = [Depends(refuse_forged), Depends(current_user)]


@router.post("/predict", response_model=Prediction, responses=ERRORS, tags=["prediction"], dependencies=LOGGED_IN)
def predict(body: PredictRequest, service: Service, history: UserHistory) -> Any:
    """Predict the main emotion of one message, and save it in the user's history unless saving is off."""
    received_at = datetime.now(UTC)
    prediction = service.predict(body.text)
    analyzed_at = datetime.now(UTC)
    history.add_message(body.text, prediction, received_at=received_at, analyzed_at=analyzed_at)
    return {**prediction, "received_at": received_at, "analyzed_at": analyzed_at}


@router.post("/batch-predict", response_model=BatchResponse, responses=ERRORS, tags=["prediction"], dependencies=LOGGED_IN)
def batch_predict(body: BatchRequest, service: Service) -> Any:
    """Predict several messages. Results keep the request order. Nothing is saved."""
    received_at = datetime.now(UTC)
    results = []
    for i, t in enumerate(body.texts):
        prediction = service.predict(t)
        analyzed_at = datetime.now(UTC)
        results.append({"index": i, **prediction, "received_at": received_at, "analyzed_at": analyzed_at})
    return {"count": len(results), "results": results}


@router.post("/explain", response_model=Explanation, responses=ERRORS, tags=["explanation"], dependencies=LOGGED_IN)
def explain(body: ExplainRequest, service: Service) -> Any:
    """Predict one message and show each term's exact contribution to every emotion's score. Nothing is saved."""
    received_at = datetime.now(UTC)
    explanation = service.explain(body.text, body.top_n)
    return {**explanation, "received_at": received_at, "analyzed_at": datetime.now(UTC)}


@router.get("/health", response_model=Health, tags=["health"],
            responses={503: {"model": Health, "description": "The model is not working"}})
def health(request: Request, response: Response) -> Any:
    """Check that the model is loaded by running a real prediction."""
    service = request.app.state.service
    try:
        if service is not None:
            service.predict("health check")
            return Health(status="ok", model_loaded=True, model=service.name, features=service.features,
                          emotions=service.emotions)
    except Exception as exc:
        logger.error("Health check failed: %s", type(exc).__name__)
    response.status_code = 503
    return Health(status="unavailable", model_loaded=service is not None)
