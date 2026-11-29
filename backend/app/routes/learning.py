from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.schemas import (
    ModelPerformanceMonitoringResponse,
    DriftReportResponse,
    ModelLineageResponse,
    FeedbackOverrideRequest,
    RecommendationFeedbackResponse
)
from app.ml.learning.feedback_logger import FeedbackLogger
from app.ml.learning.savings_attributor import sync_realized_savings
from app.ml.learning.drift_detector import detect_drift
from app.ml.learning.lineage_tracker import get_lineage_report
from app.ml.learning.retraining_prep import prepare_retraining_data
from app.ml.learning.monitor import get_performance_metrics

router = APIRouter(prefix="/intelligent-learning", tags=["Intelligent Learning Layer"])

@router.get("/monitoring", response_model=ModelPerformanceMonitoringResponse)
def get_monitoring_metrics(db: Session = Depends(get_db)):
    """
    Retrieves key model performance KPIs, acceptance/rejection ratios,
    fallback rates, and structured rejection reason code distributions.
    """
    try:
        metrics = get_performance_metrics(db)
        return metrics
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve performance monitoring metrics: {str(e)}"
        )

@router.get("/drift", response_model=DriftReportResponse)
def run_drift_detection(
    service_type: str = Query(..., description="AWS Service type: 'ec2', 's3', or 'lambda'"),
    min_samples: int = Query(100, description="Minimum logged samples required before calculating PSI"),
    db: Session = Depends(get_db)
) -> DriftReportResponse:
    """
    Runs Population Stability Index (PSI) drift calculation for input features and output predictions.
    """
    try:
        report = detect_drift(db, service_type, min_samples)
        return report
    except FileNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to run drift detection: {str(e)}"
        )

@router.post("/sync-savings", status_code=status.HTTP_200_OK)
def trigger_sync_savings(db: Session = Depends(get_db)):
    """
    Recalculates actual realized savings for EC2 (stopped hours) and S3/Lambda (prorated monthly savings).
    """
    try:
        res = sync_realized_savings(db)
        return res
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to synchronize realized savings: {str(e)}"
        )

@router.post("/expire-old", status_code=status.HTTP_200_OK)
def expire_old_recommendations(
    threshold_days: int = Query(30, description="Aging cutoff threshold in days"),
    db: Session = Depends(get_db)
):
    """
    Sweeps the database and automatically marks pending recommendations older than 30 days as Expired.
    """
    try:
        count = FeedbackLogger.sweep_expired_recommendations(db, threshold_days)
        return {
            "status": "success",
            "message": f"Successfully expired {count} recommendations older than {threshold_days} days."
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to expire recommendations: {str(e)}"
        )

@router.post("/prepare-retraining", status_code=status.HTTP_200_OK)
def trigger_prepare_retraining(
    service_type: str = Query(..., description="AWS Service type: 'ec2', 's3', or 'lambda'"),
    db: Session = Depends(get_db)
):
    """
    Gathers all terminal feedback records (Executed, Rejected, Expired) for the service,
    flattens the feature and prediction JSON structures, and exports them to retraining datasets.
    """
    try:
        res = prepare_retraining_data(db, service_type)
        if res["status"] == "no_data":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=res["message"]
            )
        return res
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to prepare retraining dataset: {str(e)}"
        )

@router.get("/lineage", response_model=ModelLineageResponse)
def get_model_lineage(db: Session = Depends(get_db)):
    """
    Constructs the end-to-end lineage path linking:
    Training Dataset Version -> Model Version (with training timestamp) -> Feedback Dataset Version.
    """
    try:
        report = get_lineage_report(db)
        return report
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve model lineage map: {str(e)}"
        )

@router.post("/feedback/{decision_id}/override", response_model=RecommendationFeedbackResponse)
def override_feedback_outcome(
    decision_id: int,
    request: FeedbackOverrideRequest,
    db: Session = Depends(get_db)
):
    """
    Operator manual override endpoint to specify rejection codes (e.g. STABILITY_RISK, FALSE_POSITIVE)
    and optional human-readable details.
    """
    try:
        res = FeedbackLogger.transition_outcome(
            db=db,
            decision_id=decision_id,
            outcome="Rejected",
            reason_code=request.reason_code,
            reason_details=request.reason_details
        )
        if not res:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No feedback record found for decision ID {decision_id}."
            )
        return res
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update feedback override: {str(e)}"
        )
