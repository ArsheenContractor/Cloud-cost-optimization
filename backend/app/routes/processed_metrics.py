from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta, timezone

from app.database import get_db
from app.models import ProcessedMetric, TelemetryMetric, CloudResource
from app.schemas import ProcessedMetricResponse
from app.preprocessing import preprocess_raw_telemetry

router = APIRouter(prefix="/processed-metrics", tags=["Data Preprocessing"])

@router.get("", response_model=None)
def get_processed_metrics(
    instance_id: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=1000),
    include_summary: bool = Query(False, description="Include preprocessing summary metrics"),
    db: Session = Depends(get_db)
):
    """
    Fetch processed and normalized telemetry records from PostgreSQL.
    Can be filtered by instance_id.
    """
    try:
        query = db.query(ProcessedMetric).filter(~ProcessedMetric.instance_id.like("synth-%"))
        if instance_id:
            query = query.filter(ProcessedMetric.instance_id == instance_id)
        
        results = query.order_by(ProcessedMetric.timestamp.desc()).limit(limit).all()
        
        if not include_summary:
            return results

        # Fetch system-wide counts for preprocessing metrics
        total_raw_telemetry = db.query(TelemetryMetric).count()
        total_resources = db.query(CloudResource).count()
        ec2_count = db.query(CloudResource).filter(CloudResource.resource_type == "ec2").count()
        s3_count = db.query(CloudResource).filter(CloudResource.resource_type == "s3").count()
        lambda_count = db.query(CloudResource).filter(CloudResource.resource_type == "lambda").count()
        total_processed_records = db.query(ProcessedMetric).count()
        
        last_metric = db.query(ProcessedMetric).order_by(ProcessedMetric.created_at.desc()).first()
        last_execution_time = last_metric.created_at if last_metric else datetime.now()

        total = len(results)
        if total == 0:
            summary = {
                "totalLogs": 0,
                "avgCpu": 0,
                "totalNetworkMb": 0.0,
                "idleDetections": 0,
                "categories": {"Low": 0, "Moderate": 0, "High": 0},
                "rawTelemetryCount": total_raw_telemetry,
                "resourcesCount": total_resources,
                "resourcesBreakdown": {
                    "ec2": ec2_count,
                    "s3": s3_count,
                    "lambda": lambda_count
                },
                "processedRecordsStored": total_processed_records,
                "featuresGenerated": 28,
                "engineStatus": "Success",
                "lastExecution": last_execution_time.isoformat() if last_execution_time else None,
                "schedulerStatus": "Running"
            }
        else:
            cpu_sum = sum(m.cpu_utilization for m in results)
            net_sum = sum(m.network_total_mb for m in results)
            idle_count = sum(1 for m in results if m.is_idle)
            low = sum(1 for m in results if m.cpu_load_category == 'Low')
            mod = sum(1 for m in results if m.cpu_load_category == 'Moderate')
            high = sum(1 for m in results if m.cpu_load_category == 'High')
            
            summary = {
                "totalLogs": total,
                "avgCpu": round(cpu_sum / total),
                "totalNetworkMb": round(net_sum, 2),
                "idleDetections": idle_count,
                "categories": {"Low": low, "Moderate": mod, "High": high},
                "rawTelemetryCount": total_raw_telemetry,
                "resourcesCount": total_resources,
                "resourcesBreakdown": {
                    "ec2": ec2_count,
                    "s3": s3_count,
                    "lambda": lambda_count
                },
                "processedRecordsStored": total_processed_records,
                "featuresGenerated": 28,
                "engineStatus": "Success",
                "lastExecution": last_execution_time.isoformat() if last_execution_time else None,
                "schedulerStatus": "Running"
            }
            
        return {
            "metrics": results,
            "summary": summary
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )

@router.post("/trigger", status_code=status.HTTP_200_OK)
def trigger_preprocessing(db: Session = Depends(get_db)):
    """
    Trigger the telemetry data preprocessing job.
    Cleans raw metrics, normalizes values, engineers features, and saves to database.
    """
    result = preprocess_raw_telemetry(db)
    if result.get("status") == "error":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result.get("error", "Preprocessing execution failed")
        )
    return result


@router.get("/activity/{resource_id}", response_model=None)
def get_resource_preprocessing_activity(
    resource_id: str,
    hours: int = Query(default=24, ge=1, le=168),
    db: Session = Depends(get_db)
):
    """
    Fetch raw telemetry vs processed metrics count series aligned by timestamp
    for a specific resource resolved from the database over the last N hours.
    """
    try:
        # 1. Resolve CloudResource to verify it exists and get its type
        resource = db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        if not resource:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resource with ID {resource_id} not found."
            )

        res_type = resource.resource_type
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=hours)

        # 2. Reuse existing backend lookup mappings conditional on resource_type
        if res_type == "ec2":
            raw_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == resource.resource_id,
                TelemetryMetric.timestamp >= start_time
            ).all()
            proc_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == resource.resource_id,
                ProcessedMetric.timestamp >= start_time
            ).all()
        elif res_type == "s3":
            raw_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == resource.resource_id,
                TelemetryMetric.timestamp >= start_time
            ).all()
            proc_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == resource.resource_id,
                ProcessedMetric.timestamp >= start_time
            ).all()
        elif res_type == "lambda":
            raw_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == resource.resource_id,
                TelemetryMetric.timestamp >= start_time
            ).all()
            proc_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == resource.resource_id,
                ProcessedMetric.timestamp >= start_time
            ).all()
        else:
            raw_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == resource.resource_id,
                TelemetryMetric.timestamp >= start_time
            ).all()
            proc_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == resource.resource_id,
                ProcessedMetric.timestamp >= start_time
            ).all()

        # Check if we have absolutely zero telemetry data
        if not raw_metrics and not proc_metrics:
            return {
                "raw": [],
                "processed": [],
                "timestamps": []
            }

        # 3. Preserve the current chart's interval structure:
        # The existing frontend chart uses 9 points representing 3-hour bins in a 24h window
        bin_timestamps = [start_time + timedelta(hours=3 * i) for i in range(9)]
        raw_counts = [0] * 9
        proc_counts = [0] * 9

        def get_bin_index(ts):
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            pct = (ts - start_time).total_seconds() / (hours * 3600)
            if pct < 0.0 or pct > 1.0:
                return -1
            return int(round(pct * 8))

        # Sum/aggregate telemetry counts in each bin
        for m in raw_metrics:
            idx = get_bin_index(m.timestamp)
            if idx != -1:
                raw_counts[idx] += 1

        for m in proc_metrics:
            idx = get_bin_index(m.timestamp)
            if idx != -1:
                proc_counts[idx] += 1

        return {
            "raw": raw_counts,
            "processed": proc_counts,
            "timestamps": [ts.isoformat() for ts in bin_timestamps]
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )
