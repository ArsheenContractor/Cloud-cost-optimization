import sys
import os
from sqlalchemy import text
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import engine

def add_indexes():
    with engine.connect() as conn:
        print("Creating composite indexes for rapid telemetry lookups...")
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_telemetry_res_metric_ts ON telemetry_metrics (resource_id, metric_name, timestamp);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_processed_inst_ts ON processed_metrics (instance_id, timestamp);"))
        conn.commit()
        print("Indexes created successfully!")

if __name__ == "__main__":
    add_indexes()
