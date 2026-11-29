from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, timedelta, timezone

from app.database import get_db
from app.models import TelemetryMetric
from app.schemas import TelemetryMetricResponse
from app.preprocessing.data_processor import pivot_telemetry_metrics

router = APIRouter(prefix="/metrics", tags=["CloudWatch Telemetry"])


@router.get("/count", status_code=status.HTTP_200_OK)
def read_telemetry_count(db: Session = Depends(get_db)):
    """
    Fetch the total count of telemetry samples in the database.
    """
    try:
        count = db.query(TelemetryMetric).count()
        return {"count": count}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )


@router.get("/{instance_id}", response_model=List[TelemetryMetricResponse])
def read_instance_metrics(
    instance_id: str, 
    hours: int = Query(default=24, ge=1, le=168), 
    db: Session = Depends(get_db)
):
    """
    Fetch CloudWatch CPU & Network metrics from the database for a specific instance.
    This performs a read-only database query filtered by the requested time window.
    """
    try:
        start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.instance_id == instance_id,
            TelemetryMetric.timestamp >= start_time
        ).order_by(TelemetryMetric.timestamp.asc()).all()
        
        return pivot_telemetry_metrics(metrics)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )


@router.get("", response_model=None)
def read_all_metrics(
    summary: bool = Query(False, description="Return aggregated telemetry summary series across all resources"),
    hours: int = Query(default=24, ge=1, le=168),
    db: Session = Depends(get_db)
):
    try:
        start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        if not summary:
            metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.timestamp >= start_time,
                ~TelemetryMetric.instance_id.like("synth-%")
            ).order_by(TelemetryMetric.timestamp.asc()).limit(1000).all()
            return pivot_telemetry_metrics(metrics)

        metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.timestamp >= start_time,
            ~TelemetryMetric.instance_id.like("synth-%")
        ).order_by(TelemetryMetric.timestamp.asc()).all()

        pivoted = pivot_telemetry_metrics(metrics)
        if not pivoted:
            return {"ec2": [0]*hours, "s3": [0]*hours, "lambda": [0]*hours, "timestamps": []}

        unique_timestamps = sorted(list(set(m.timestamp for m in pivoted)))

        ec2_series = []
        s3_series = []
        lambda_series = []

        for ts in unique_timestamps:
            ts_metrics = [m for m in pivoted if m.timestamp == ts]
            
            ec2_vals = [getattr(m, "cpu_utilization", None) for m in ts_metrics if getattr(m, "resource_type", "ec2") == "ec2"]
            ec2_vals = [v for v in ec2_vals if v is not None]
            ec2_avg = round(sum(ec2_vals) / len(ec2_vals)) if ec2_vals else 0
            ec2_series.append(ec2_avg)

            s3_vals = [getattr(m, "bucket_size_bytes", None) for m in ts_metrics if getattr(m, "resource_type", "ec2") == "s3"]
            s3_vals = [v for v in s3_vals if v is not None]
            s3_avg_mb = round((sum(s3_vals) / (1024.0 * 1024.0)) / len(s3_vals)) if s3_vals else 0
            s3_series.append(s3_avg_mb)

            lambda_vals = [getattr(m, "invocations", None) for m in ts_metrics if getattr(m, "resource_type", "ec2") == "lambda"]
            lambda_vals = [v for v in lambda_vals if v is not None]
            lambda_avg = round(sum(lambda_vals) / len(lambda_vals)) if lambda_vals else 0
            lambda_series.append(lambda_avg)

        return {
            "ec2": ec2_series,
            "s3": s3_series,
            "lambda": lambda_series,
            "timestamps": [ts.isoformat() for ts in unique_timestamps]
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch telemetry metrics: {str(e)}"
        )

