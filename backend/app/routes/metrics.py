from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import TelemetryMetric
from app.schemas import TelemetryMetricResponse
from app.mock_services import get_mock_metrics

router = APIRouter(prefix="/metrics", tags=["CloudWatch Telemetry"])

@router.get("/{instance_id}", response_model=List[TelemetryMetricResponse])
def read_instance_metrics(
    instance_id: str, 
    hours: int = Query(default=24, ge=1, le=168), 
    db: Session = Depends(get_db)
):
    """
    Fetch CloudWatch CPU & Memory metrics from the database for a specific instance.
    If database is offline or empty, falls back to randomized mock telemetry curves.
    """
    try:
        metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.instance_id == instance_id
        ).order_by(TelemetryMetric.timestamp.asc()).all()
        
        if not metrics:
            return get_mock_metrics(instance_id, hours)
        return metrics
    except Exception:
        # DB offline fallback
        return get_mock_metrics(instance_id, hours)
