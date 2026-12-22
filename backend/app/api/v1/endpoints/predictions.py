"""XGBoost placement readiness prediction & SHAP history endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.prediction import (
    PlacementPredictRequest,
    PlacementPredictResponse,
    PredictionHistoryResponse,
    PredictionRead,
)
from app.services.prediction_service import PredictionService

router = APIRouter()


@router.post(
    "/placement",
    response_model=PlacementPredictResponse,
    dependencies=[Depends(require_csrf)],
    summary="Predict Placement Readiness (XGBoost + SHAP)",
)
async def predict_placement(
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    payload: Annotated[PlacementPredictRequest | None, Body()] = None,
) -> PlacementPredictResponse:
    """Run XGBoost inference on student's latest profile with optional SHAP values."""
    ip, ua = get_client_meta(request)
    opts = payload or PlacementPredictRequest()
    svc = PredictionService(db)
    result = await svc.predict_placement(
        current_user.id,
        include_shap=opts.include_shap,
        ip_address=ip,
        user_agent=ua,
    )
    return PlacementPredictResponse(**result)


@router.get(
    "",
    response_model=PredictionHistoryResponse,
    summary="List Student Prediction History",
)
async def list_predictions(
    current_user: CurrentUserDep,
    db: DbSessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PredictionHistoryResponse:
    """List persisted placement predictions and SHAP explanations newest-first."""
    svc = PredictionService(db)
    rows, total = await svc.list_predictions(current_user.id, limit=limit, offset=offset)
    return PredictionHistoryResponse(
        total=total,
        items=[PredictionRead.model_validate(r) for r in rows],
    )


@router.get(
    "/{prediction_id}",
    response_model=PredictionRead,
    summary="Get Prediction Details",
)
async def get_prediction(
    prediction_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> PredictionRead:
    """Retrieve a single prediction record and SHAP breakdown owned by the caller."""
    svc = PredictionService(db)
    pred = await svc.get_prediction(current_user.id, prediction_id)
    return PredictionRead.model_validate(pred)
