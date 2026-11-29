import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models import RecommendationFeedback, CloudResource, AutomationAuditLog
from app.automation.automation_engine import calculate_actual_stopped_hours
from app.services.pricing import get_ec2_hourly_rate

logger = logging.getLogger("app.ml.learning.savings_attributor")

def sync_realized_savings(db: Session) -> dict:
    """
    Queries executed recommendations and updates their realized cost savings.
    - EC2: Accrues savings based on actual stopped hours from audit logs.
    - S3 / Lambda: Accrues savings proportionally over time (prorated by hours elapsed
      since execution, capped at 100% after 730 hours).
    """
    executed_records = db.query(RecommendationFeedback).filter(
        RecommendationFeedback.outcome == "Executed"
    ).all()

    ec2_count = 0
    s3_lambda_count = 0
    total_realized = 0.0

    for rec in executed_records:
        try:
            if rec.resource_type == "ec2":
                # Compute stopped hours using audit logs
                stopped_hours = calculate_actual_stopped_hours(rec.resource_id, db)
                
                # Fetch hourly rate
                resource = db.query(CloudResource).filter(
                    CloudResource.resource_id == rec.resource_id
                ).first()
                
                rate = 0.0
                if resource:
                    rate = get_ec2_hourly_rate(resource.instance_type)
                
                realized = stopped_hours * rate
                rec.realized_savings = round(realized, 2)
                rec.attribution_method = "EC2_STOPPED_HOURS"
                ec2_count += 1
                total_realized += realized

            elif rec.resource_type in ["s3", "lambda"]:
                # Find the execution timestamp from the successful audit log
                log = db.query(AutomationAuditLog).filter(
                    AutomationAuditLog.instance_id == rec.resource_id,
                    AutomationAuditLog.status == "SUCCESS",
                    AutomationAuditLog.action.in_(["DELETE", "TRANSITION_GLACIER", "RESIZE_MEMORY"])
                ).order_by(AutomationAuditLog.created_at.desc()).first()

                # Fallback to updated_at if audit log is missing
                exec_time = log.created_at if log else rec.updated_at
                if exec_time.tzinfo is None:
                    exec_time = exec_time.replace(tzinfo=timezone.utc)

                now_time = datetime.now(timezone.utc)
                elapsed_hours = max(0.0, (now_time - exec_time).total_seconds() / 3600.0)
                
                # Accrue savings up to 100% of predicted monthly savings after 730 hours (1 month)
                accrual_ratio = min(1.0, elapsed_hours / 730.0)
                realized = accrual_ratio * rec.predicted_savings
                
                rec.realized_savings = round(realized, 2)
                rec.attribution_method = f"{rec.resource_type.upper()}_ACCUMULATION"
                s3_lambda_count += 1
                total_realized += realized

        except Exception as e:
            logger.error(f"Error calculating realized savings for decision {rec.decision_id}: {str(e)}")

    if len(executed_records) > 0:
        db.commit()
        logger.info(f"Synchronized realized savings for {len(executed_records)} recommendations. Total realized: ${total_realized:.2f}")

    return {
        "status": "success",
        "ec2_updated_count": ec2_count,
        "s3_lambda_updated_count": s3_lambda_count,
        "total_realized_savings": round(total_realized, 2)
    }
