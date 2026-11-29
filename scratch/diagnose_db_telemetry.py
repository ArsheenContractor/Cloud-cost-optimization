import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import TelemetryMetric, SystemEvent, CloudResource
from app.config import settings
from datetime import datetime, timezone

def diagnose():
    db = SessionLocal()
    print("=== LIVE DATABASE & SCHEDULER DIAGNOSTIC ===")
    print(f"AWS Mock Mode: {settings.is_aws_mock_mode()}")
    print(f"AWS Access Key ID: {settings.AWS_ACCESS_KEY_ID[:4]}...")
    print(f"AWS Region: {settings.AWS_DEFAULT_REGION}")
    print(f"Scheduler Enabled: {settings.SCHEDULER_ENABLED}")
    print(f"Scheduler Interval Seconds: {settings.SCHEDULER_INTERVAL_SECONDS}")
    
    # 1. Inspect resources
    resources = db.query(CloudResource).all()
    print(f"\nMonitored Resources in DB ({len(resources)} total):")
    for r in resources:
        print(f"  - {r.resource_id} ({r.resource_type}, state={r.state})")
        
    # 2. Inspect latest telemetry_metrics
    latest_metric = db.query(TelemetryMetric).order_by(TelemetryMetric.timestamp.desc()).first()
    total_metrics = db.query(TelemetryMetric).count()
    print(f"\nTelemetryMetrics in DB ({total_metrics} total rows):")
    if latest_metric:
        print(f"  - Latest Metric Timestamp: {latest_metric.timestamp}")
        print(f"  - Latest Resource ID: {latest_metric.resource_id}")
        print(f"  - Metric Name: {latest_metric.metric_name}")
        print(f"  - Metric Value: {latest_metric.metric_value}")
    else:
        print("  - No TelemetryMetric rows found in DB!")

    # 3. Inspect recent SystemEvents for SCHEDULER and COLLECTOR
    print("\nRecent System Events (COLLECTOR / SCHEDULER):")
    events = db.query(SystemEvent).filter(SystemEvent.engine.in_(["COLLECTOR", "SCHEDULER", "SYSTEM"])).order_by(SystemEvent.timestamp.desc()).limit(15).all()
    for e in events:
        print(f"  [{e.timestamp}] [{e.engine}] [{e.status}] {e.message}")
        
    db.close()

if __name__ == "__main__":
    diagnose()
