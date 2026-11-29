import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from datetime import datetime, timezone, timedelta
from app.database import SessionLocal
from app.models import ProcessedMetric, CloudResource, TelemetryMetric, OptimizationDecision

db = SessionLocal()
try:
    resources = db.query(CloudResource).all()
    print(f"Total Resources: {len(resources)}")
    for res in resources:
        print(f"Resource: {res.resource_id} ({res.resource_type}) | Region: {res.region} | State: {res.state}")
        
        # Display latest telemetry metrics
        metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == res.resource_id
        ).order_by(TelemetryMetric.timestamp.desc()).limit(5).all()
        for m in metrics:
            print(f"  Telemetry -> Time: {m.timestamp} | Metric: {m.metric_name} | Value: {m.metric_value}")
            
        # Display optimization decisions
        dec = db.query(OptimizationDecision).filter(
            OptimizationDecision.instance_id == res.resource_id,
            OptimizationDecision.is_active == True
        ).first()
        if dec:
            print(f"  Decision -> Recommendation: {dec.decision} | Savings: ${dec.estimated_monthly_savings} | Confidence: {dec.confidence_score} | Risk: {dec.risk_level}")
finally:
    db.close()
