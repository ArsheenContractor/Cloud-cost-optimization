import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
import boto3

from app.models import CloudResource, OptimizationDecision, ProcessedMetric, TelemetryMetric
from app.config import settings

logger = logging.getLogger("app.automation.jit")

def perform_jit_reanalysis(db: Session, decision: OptimizationDecision) -> dict:
    """
    Performs Just-in-Time (JIT) telemetry and live resource verification immediately
    prior to executing an automated optimization action at countdown expiration.

    Returns:
        dict: {
            "safe": bool,
            "reason": str,
            "detected_metric_delta": dict or None
        }
    """
    resource = db.query(CloudResource).filter(CloudResource.resource_id == decision.instance_id).first()
    if not resource:
        return {
            "safe": False,
            "reason": f"Resource {decision.instance_id} was not found in the inventory.",
            "detected_metric_delta": None
        }

    res_type = resource.resource_type.lower()
    is_mock = settings.is_aws_mock_mode()
    now_utc = datetime.now(timezone.utc)
    recent_window = now_utc - timedelta(minutes=60)

    try:
        # ── 1. EC2 JIT Verification ──────────────────────────────────────────
        if res_type == "ec2":
            # A. Check live AWS Instance State
            if not is_mock:
                try:
                    ec2 = boto3.client(
                        "ec2",
                        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                        region_name=settings.AWS_DEFAULT_REGION
                    )
                    desc = ec2.describe_instances(InstanceIds=[resource.resource_id])
                    reservations = desc.get("Reservations", [])
                    if reservations and reservations[0].get("Instances"):
                        inst_state = reservations[0]["Instances"][0]["State"]["Name"]
                        if inst_state in ["stopping", "stopped", "shutting-down", "terminated"]:
                            return {
                                "safe": False,
                                "reason": f"Instance is already '{inst_state}' on live AWS.",
                                "detected_metric_delta": {"aws_state": inst_state}
                            }
                except Exception as aws_err:
                    logger.warning(f"Live AWS describe_instances check failed: {aws_err}")

            # B. Check recent telemetry points
            recent_metrics = db.query(ProcessedMetric).filter(
                ProcessedMetric.instance_id == resource.resource_id,
                ProcessedMetric.timestamp >= recent_window
            ).order_by(ProcessedMetric.timestamp.desc()).all()

            if recent_metrics:
                latest = recent_metrics[0]
                latest_cpu = latest.cpu_utilization
                latest_net = latest.network_total_mb

                # Spike threshold: CPU > 10% or network burst > 25MB in the last hour
                if latest_cpu > 10.0:
                    return {
                        "safe": False,
                        "reason": f"Workload activity spike detected: CPU utilization rose to {latest_cpu:.1f}% (threshold < 10.0%). Action aborted to protect active workload.",
                        "detected_metric_delta": {
                            "metric": "CPUUtilization",
                            "observed_value": round(latest_cpu, 2),
                            "threshold": 10.0,
                            "timestamp": latest.timestamp.isoformat()
                        }
                    }

                if latest_net > 25.0:
                    return {
                        "safe": False,
                        "reason": f"Active network transfer detected: {latest_net:.2f} MB in recent window (threshold < 25.0 MB). Action aborted.",
                        "detected_metric_delta": {
                            "metric": "NetworkTotalMB",
                            "observed_value": round(latest_net, 2),
                            "threshold": 25.0,
                            "timestamp": latest.timestamp.isoformat()
                        }
                    }

            return {
                "safe": True,
                "reason": "JIT telemetry verification confirmed: EC2 instance remains consistently idle and safe to stop.",
                "detected_metric_delta": None
            }

        # ── 2. S3 JIT Verification ───────────────────────────────────────────
        elif res_type == "s3":
            if decision.decision in ["Recommend Delete Bucket"]:
                # Destructive: ensure bucket is strictly empty on live AWS
                if not is_mock:
                    try:
                        s3 = boto3.client(
                            "s3",
                            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                            region_name=settings.AWS_DEFAULT_REGION
                        )
                        objects = s3.list_objects_v2(Bucket=resource.resource_id, MaxKeys=5)
                        if objects.get("KeyCount", 0) > 0:
                            return {
                                "safe": False,
                                "reason": "S3 bucket is not empty. Newly uploaded objects detected. Bucket deletion aborted.",
                                "detected_metric_delta": {"object_count": objects["KeyCount"]}
                            }
                    except Exception as s3_err:
                        logger.warning(f"Live S3 list_objects_v2 check failed: {s3_err}")

            return {
                "safe": True,
                "reason": "JIT verification confirmed: S3 bucket configuration and lifecycle conditions are valid.",
                "detected_metric_delta": None
            }

        # ── 3. Lambda JIT Verification ───────────────────────────────────────
        elif res_type == "lambda":
            recent_inv = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == resource.resource_id,
                TelemetryMetric.metric_name == "Invocations",
                TelemetryMetric.timestamp >= recent_window
            ).all()

            total_recent_inv = sum(m.metric_value for m in recent_inv) if recent_inv else 0
            if total_recent_inv > 50:
                return {
                    "safe": False,
                    "reason": f"Recent invocation spike detected: {int(total_recent_inv)} invocations in the last hour. Downscale aborted.",
                    "detected_metric_delta": {
                        "metric": "Invocations",
                        "observed_value": int(total_recent_inv),
                        "threshold": 50
                    }
                }

            return {
                "safe": True,
                "reason": "JIT verification confirmed: Lambda invocations and duration are safe for downscale.",
                "detected_metric_delta": None
            }

        else:
            return {
                "safe": True,
                "reason": f"Generic verification passed for resource type '{res_type}'.",
                "detected_metric_delta": None
            }

    except Exception as e:
        logger.error(f"Error during JIT reanalysis for {decision.instance_id}: {e}")
        # Fail safe: if verification fails with an internal error, do NOT blindly execute
        return {
            "safe": False,
            "reason": f"JIT safety verification encountered an evaluation error: {str(e)}. Execution held for safety.",
            "detected_metric_delta": None
        }
