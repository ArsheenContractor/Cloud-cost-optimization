from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from app.models import TelemetryMetric, ProcessedMetric, CloudResource
from app.services.event_service import log_system_event

def pivot_telemetry_metrics(metrics: list) -> list:
    grouped = {}
    for m in metrics:
        key = (m.resource_id, m.timestamp)
        if key not in grouped:
            grouped[key] = {
                "id": m.id,
                "instance_id": m.resource_id,
                "timestamp": m.timestamp,
                "resource_type": m.resource_type,
                "cpu_utilization": None,
                "memory_utilization": None,
                "network_in": None,
                "network_out": None,
                "bucket_size_bytes": None,
                "number_of_objects": None,
                "invocations": None,
                "errors": None,
                "duration": None,
                "created_at": m.created_at
            }
        
        if m.metric_name == "CPUUtilization":
            grouped[key]["cpu_utilization"] = m.metric_value
        elif m.metric_name == "NetworkIn":
            grouped[key]["network_in"] = m.metric_value
        elif m.metric_name == "NetworkOut":
            grouped[key]["network_out"] = m.metric_value
        elif m.metric_name == "MemoryUtilization":
            grouped[key]["memory_utilization"] = m.metric_value
        elif m.metric_name == "BucketSizeBytes":
            grouped[key]["bucket_size_bytes"] = m.metric_value
        elif m.metric_name == "NumberOfObjects":
            grouped[key]["number_of_objects"] = m.metric_value
        elif m.metric_name == "Invocations":
            grouped[key]["invocations"] = m.metric_value
        elif m.metric_name == "Errors":
            grouped[key]["errors"] = m.metric_value
        elif m.metric_name == "Duration":
            grouped[key]["duration"] = m.metric_value

    class CompatibilityMetric:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
                
    return [CompatibilityMetric(**v) for v in grouped.values()]

def preprocess_raw_telemetry(db: Session, hours: int = 24) -> dict:
    """
    Reads raw telemetry logs from the database, cleans and normalizes the metrics
    for all monitored resource types (EC2 Instances, S3 Buckets, and Lambda Functions),
    performs feature engineering, and upserts them to processed_metrics.
    """
    try:
        time_cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)
        raw_metrics = db.query(TelemetryMetric).filter(TelemetryMetric.timestamp >= time_cutoff).all()
        pivoted_metrics = pivot_telemetry_metrics(raw_metrics)
        
        # Pre-index existing ProcessedMetric records for instant O(1) in-memory lookup
        existing_pm_list = db.query(ProcessedMetric).filter(ProcessedMetric.timestamp >= time_cutoff).all()
        existing_map = {(pm.instance_id, pm.timestamp): pm for pm in existing_pm_list}
        
        # Pre-group raw telemetry by (resource_id, metric_name) to avoid N*M list iterations
        from collections import defaultdict
        metrics_by_res_metric = defaultdict(list)
        for m in raw_metrics:
            if m.metric_value is not None:
                metrics_by_res_metric[(m.resource_id, m.metric_name)].append((m.timestamp, m.metric_value))
        
        processed_count = 0
        new_inserted = 0
        updated = 0
        
        for metric in pivoted_metrics:
            res_type = getattr(metric, "resource_type", "ec2")
            
            if res_type == "ec2":
                cpu_val = metric.cpu_utilization if metric.cpu_utilization is not None else 0.0
                net_in_val = metric.network_in if metric.network_in is not None else 0.0
                net_out_val = metric.network_out if metric.network_out is not None else 0.0
                
                cpu_norm = round(cpu_val / 100.0, 4)
                
                t_window_start = metric.timestamp - timedelta(hours=3)
                res_history = metrics_by_res_metric.get((metric.instance_id, "CPUUtilization"), [])
                cpu_values = [v for ts, v in res_history if t_window_start <= ts <= metric.timestamp]
                
                if cpu_values:
                    rolling_avg = round(sum(cpu_values) / len(cpu_values), 2)
                else:
                    rolling_avg = round(cpu_val, 2)
                    
                net_total_mb = round((net_in_val + net_out_val) / (1024.0 * 1024.0), 4)
                
                if cpu_val <= 10.0:
                    category = "Low"
                elif cpu_val <= 40.0:
                    category = "Moderate"
                else:
                    category = "High"
                    
                is_idle_flag = (cpu_val < 5.0) and (net_total_mb < 5.0)
                
            elif res_type == "s3":
                size_val = metric.bucket_size_bytes if metric.bucket_size_bytes is not None else 0.0
                objects_val = metric.number_of_objects if metric.number_of_objects is not None else 0.0
                
                cpu_val = objects_val
                cpu_norm = round(min(1.0, objects_val / 10000.0), 4)
                t_window_start = metric.timestamp - timedelta(hours=3)
                res_history = metrics_by_res_metric.get((metric.instance_id, "NumberOfObjects"), [])
                obj_values = [v for ts, v in res_history if t_window_start <= ts <= metric.timestamp]
                if obj_values:
                    rolling_avg = round(sum(obj_values) / len(obj_values), 2)
                else:
                    rolling_avg = round(objects_val, 2)
                    
                net_total_mb = round(size_val / (1024.0 * 1024.0), 4)
                
                if net_total_mb < 100.0:
                    category = "Low"
                elif net_total_mb < 10000.0:
                    category = "Moderate"
                else:
                    category = "High"
                    
                is_idle_flag = (objects_val == 0.0 or size_val == 0.0)
                
            elif res_type == "lambda":
                inv_val = metric.invocations if metric.invocations is not None else 0.0
                dur_val = metric.duration if metric.duration is not None else 0.0
                
                cpu_val = inv_val
                cpu_norm = round(inv_val / 1000.0, 4)
                
                t_window_start = metric.timestamp - timedelta(hours=3)
                res_history = metrics_by_res_metric.get((metric.instance_id, "Invocations"), [])
                inv_values = [v for ts, v in res_history if t_window_start <= ts <= metric.timestamp]
                if inv_values:
                    rolling_avg = round(sum(inv_values) / len(inv_values), 2)
                else:
                    rolling_avg = round(inv_val, 2)
                    
                net_total_mb = round(dur_val, 4)
                
                if inv_val == 0.0:
                    category = "Low"
                elif inv_val <= 1000.0:
                    category = "Moderate"
                else:
                    category = "High"
                    
                is_idle_flag = (inv_val == 0.0)
                
            else:
                continue
                
            # Ingest / Upsert into processed_metrics
            existing = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == metric.instance_id,
                ProcessedMetric.timestamp == metric.timestamp
            ).first()
            
            if existing:
                existing.cpu_utilization = round(cpu_val, 2)
                existing.cpu_normalized = cpu_norm
                existing.rolling_average_cpu = rolling_avg
                existing.network_total_mb = net_total_mb
                existing.cpu_load_category = category
                existing.is_idle = is_idle_flag
                existing.timestamp = metric.timestamp
                updated += 1
            else:
                pm = ProcessedMetric(
                    instance_id=metric.instance_id,
                    raw_metric_id=metric.id,
                    timestamp=metric.timestamp,
                    cpu_utilization=round(cpu_val, 2),
                    cpu_normalized=cpu_norm,
                    rolling_average_cpu=rolling_avg,
                    network_total_mb=net_total_mb,
                    cpu_load_category=category,
                    is_idle=is_idle_flag
                )
                db.add(pm)
                new_inserted += 1
                
            processed_count += 1
            
        db.commit()
        log_system_event(
            db, 
            "PREPROCESSING", 
            "SUCCESS", 
            f"Telemetry Data Preprocessing job completed: processed {processed_count} resources (inserted {new_inserted}, updated {updated})."
        )
        return {
            "status": "success",
            "total_processed": processed_count,
            "new_inserted": new_inserted,
            "updated": updated
        }
    except Exception as e:
        db.rollback()
        log_system_event(
            db, 
            "PREPROCESSING", 
            "ERROR", 
            f"Telemetry Data Preprocessing job failed: {str(e)}"
        )
        return {
            "status": "error",
            "error": str(e)
        }
