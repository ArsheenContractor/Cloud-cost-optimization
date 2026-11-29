import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.models import TelemetryMetric, ProcessedMetric

def main():
    db = SessionLocal()
    try:
        inst_id = "i-0c4be6217a0dfbb57"
        
        # 1. Raw Telemetry Metrics for CPUUtilization
        raw_cpu = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == inst_id,
            TelemetryMetric.metric_name == "CPUUtilization"
        ).order_by(TelemetryMetric.timestamp.asc()).all()
        
        print(f"=== RAW CPU METRICS ({len(raw_cpu)} rows) ===")
        for r in raw_cpu:
            print(f"  ID: {r.id} | Timestamp: {r.timestamp.isoformat()} | Value: {r.metric_value}")
            
        # 2. Processed Metrics
        proc_metrics = db.query(ProcessedMetric).filter(
            ProcessedMetric.instance_id == inst_id
        ).order_by(ProcessedMetric.timestamp.asc()).all()
        
        print(f"\n=== PROCESSED METRICS ({len(proc_metrics)} rows) ===")
        for p in proc_metrics:
            print(f"  ID: {p.id} | Timestamp: {p.timestamp.isoformat()} | CPU: {p.cpu_utilization} | Category: {p.cpu_load_category}")
            
        raw_timestamps = set(r.timestamp.isoformat() for r in raw_cpu)
        proc_timestamps = set(p.timestamp.isoformat() for p in proc_metrics)
        
        extra_in_proc = proc_timestamps - raw_timestamps
        print(f"\nTimestamps in Processed but NOT in Raw CPU ({len(extra_in_proc)}):")
        for t in sorted(extra_in_proc):
            print(f"  - {t}")

    finally:
        db.close()

if __name__ == "__main__":
    main()
