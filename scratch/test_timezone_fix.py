import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from dotenv import load_dotenv
load_dotenv(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", ".env")), override=True)

from datetime import datetime, timezone
from sqlalchemy import text
from app.database import SessionLocal
from app.models import TelemetryMetric
from app.collector.aws_collector import EC2Collector

def test_tz():
    db = SessionLocal()
    
    # Check max timestamp BEFORE test
    max_before = db.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
    print(f"MAX(timestamp) BEFORE test: {max_before}")
    
    # Test inserting metric with proper timezone-aware UTC datetime
    now_utc = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    print(f"Current UTC time: {now_utc}")
    
    # Perform _sync_live on EC2Collector
    collector = EC2Collector(db, is_mock=False)
    collector._sync_live()
    
    # Check max timestamp AFTER sync
    max_after = db.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
    print(f"MAX(timestamp) AFTER test: {max_after}")
    
    db.close()

if __name__ == "__main__":
    test_tz()
