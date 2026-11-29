import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

import time
import asyncio
from datetime import datetime, timezone, timedelta
from app.config import settings, parse_interval_to_seconds
from app.services.scheduler import ConfigurableScheduler, progress_tracker, run_pipeline_sync
from app.database import SessionLocal
from app.services.event_service import log_system_event

def test_interval_parsing():
    assert parse_interval_to_seconds("5m") == 300
    assert parse_interval_to_seconds("300s") == 300
    assert parse_interval_to_seconds("1h") == 3600
    print("[PASS] Interval parsing test passed. TELEMETRY_COLLECTION_INTERVAL='5m' parses to 300s.")

def test_settings_interval():
    assert settings.SCHEDULER_INTERVAL_SECONDS == 300
    print(f"[PASS] Settings SCHEDULER_INTERVAL_SECONDS = {settings.SCHEDULER_INTERVAL_SECONDS}s.")

if __name__ == "__main__":
    test_interval_parsing()
    test_settings_interval()
