import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from dotenv import load_dotenv
load_dotenv(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", ".env")), override=True)

from sqlalchemy import create_engine, text
from app.database import SessionLocal
from app.models import TelemetryMetric

def debug_query():
    db = SessionLocal()
    
    print("=== DEBUGGING TIMESTAMP COMPARISON IN cloud_cost_platform ===")
    
    # Raw SQL query for max timestamp
    raw_max = db.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
    print(f"Raw SQL 'SELECT MAX(timestamp)': {raw_max} (Type: {type(raw_max)})")
    
    # ORM query for max timestamp
    orm_latest = db.query(TelemetryMetric).order_by(TelemetryMetric.timestamp.desc()).first()
    print(f"ORM latest.timestamp: {orm_latest.timestamp} (Type: {type(orm_latest.timestamp)})")
    print(f"ORM latest resource_id: {orm_latest.resource_id}, metric: {orm_latest.metric_name}, val: {orm_latest.metric_value}")
    
    # Distinct timestamps in top 20 latest
    top20 = db.execute(text("SELECT DISTINCT timestamp FROM telemetry_metrics ORDER BY timestamp DESC LIMIT 20;")).fetchall()
    print("\nTop 20 Distinct Timestamps in DB:")
    for row in top20:
        print(f"  - {row[0]}")
        
    db.close()

if __name__ == "__main__":
    debug_query()
