"""The four API endpoints."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.app.schemas import (
    BatchRequest, BatchResponse, ErrorResponse, Explanation, ExplainRequest, Health, Prediction, PredictRequest,
)
from backend.app.service import EmotionService

logger = logging.getLogger("emotis")


def get_service(request: Request) -> EmotionService:
    if request.app.state.service is None:
        raise HTTPException(503, "The model is not loaded.")
    return request.app.state.service


Service = Annotated[EmotionService, Depends(get_service)]
ERRORS: dict[int | str, dict[str, Any]] = {
    413: {"model": ErrorResponse, "description": "The body is too large"},
    422: {"model": ErrorResponse, "description": "Invalid input"},
    429: {"model": ErrorResponse, "description": "Too many requests; Retry-After says how many seconds to wait"},
    500: {"model": ErrorResponse, "description": "Unexpected error"},
    503: {"model": ErrorResponse, "description": "The model is not loaded"},
}
router = APIRouter(prefix="/api")


@router.post("/predict", response_model=Prediction, responses=ERRORS, tags=["prediction"])
def predict(body: PredictRequest, service: Service) -> Any:
    """Predict the main emotion of one message."""
    return service.predict(body.text)


@router.post("/batch-predict", response_model=BatchResponse, responses=ERRORS, tags=["prediction"])
def batch_predict(body: BatchRequest, service: Service) -> Any:
    """Predict several messages. Results keep the request order."""
    results = [{"index": i, **service.predict(t)} for i, t in enumerate(body.texts)]
    return {"count": len(results), "results": results}


@router.post("/explain", response_model=Explanation, responses=ERRORS, tags=["explanation"])
def explain(body: ExplainRequest, service: Service) -> Any:
    """Predict one message and show each term's exact contribution to every emotion's score."""
    return service.explain(body.text, body.top_n)


@router.get("/health", response_model=Health, tags=["health"],
            responses={503: {"model": Health, "description": "The model is not working"}})
def health(request: Request, response: Response) -> Any:
    """Check that the model is loaded by running a real prediction."""
    service = request.app.state.service
    try:
        if service is not None:
            service.predict("health check")
            return Health(status="ok", model_loaded=True, model=service.name, features=service.features)
    except Exception as exc:
        logger.error("Health check failed: %s", type(exc).__name__)
    response.status_code = 503
    return Health(status="unavailable", model_loaded=service is not None)
