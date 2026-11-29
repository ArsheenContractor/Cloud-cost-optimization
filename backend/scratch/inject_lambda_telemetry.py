import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import random
from datetime import datetime, timedelta, timezone
from app.database import SessionLocal
from app.models import TelemetryMetric, ProcessedMetric

def inject():
    db = SessionLocal()
    try:
        res_id = "cloud-demo-lambda-2"
        now_utc = datetime.now(timezone.utc)
        
        # Clear existing
        db.query(ProcessedMetric).filter(ProcessedMetric.instance_id == res_id).delete()
        db.query(TelemetryMetric).filter(TelemetryMetric.resource_id == res_id).delete()
        db.commit()

        random.seed(42)
        for h in range(24, 0, -1):
            ts = (now_utc - timedelta(hours=h)).replace(minute=0, second=0, microsecond=0)
            inv = float(random.randint(1800, 2400))
            dur = float(random.randint(170, 210))
            mem = round(random.uniform(13.5, 15.5), 1)

            db.add(TelemetryMetric(resource_id=res_id, resource_type="lambda", metric_name="Invocations", metric_value=inv, timestamp=ts))
            db.add(TelemetryMetric(resource_id=res_id, resource_type="lambda", metric_name="Duration", metric_value=dur, timestamp=ts))
            db.add(TelemetryMetric(resource_id=res_id, resource_type="lambda", metric_name="MemoryUtilization", metric_value=mem, timestamp=ts))
            db.add(TelemetryMetric(resource_id=res_id, resource_type="lambda", metric_name="Errors", metric_value=0.0, timestamp=ts))
            db.add(ProcessedMetric(
                instance_id=res_id, 
                timestamp=ts, 
                cpu_utilization=inv, 
                cpu_normalized=round(inv / 1000.0, 4),
                rolling_average_cpu=inv,
                network_total_mb=dur, 
                cpu_load_category="High",
                is_idle=False
            ))
        
        db.commit()
        print("Successfully injected 24h telemetry for cloud-demo-lambda-2!")
    finally:
        db.close()

if __name__ == "__main__":
    inject()
