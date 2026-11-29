import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

import time
import asyncio
from datetime import datetime, timezone
from app.services.scheduler import ConfigurableScheduler, progress_tracker, run_pipeline_sync
from app.database import SessionLocal
from app.models import SystemEvent

async def run_simulation():
    print("=== STARTING SCHEDULER LIFECYCLE SIMULATION ===")
    
    # Create test scheduler instance with 3-second interval
    test_scheduler = ConfigurableScheduler()
    test_scheduler.interval_seconds = 3
    test_scheduler.enabled = True
    
    print(f"[TEST] Scheduler configured with interval_seconds = {test_scheduler.interval_seconds}s")
    
    # 1. Start scheduler
    test_scheduler.start()
    print("[TEST] test_scheduler.start() called.")
    
    # Let it sleep and run 1 automatic execution
    print("[TEST] Waiting 7 seconds to capture first background execution cycle...")
    await asyncio.sleep(7)
    
    # Check DB logs for SCHEDULER events
    db = SessionLocal()
    events = db.query(SystemEvent).filter(SystemEvent.engine == "SCHEDULER").order_by(SystemEvent.timestamp.desc()).limit(10).all()
    print("\n--- RECENT SCHEDULER SYSTEM EVENTS IN DATABASE ---")
    for evt in reversed(events):
        print(f"[{evt.timestamp.strftime('%Y-%m-%d %H:%M:%S')}] [{evt.status}] {evt.message}")
    db.close()
    
    # Stop test scheduler
    test_scheduler.stop()
    print("\n=== SIMULATION FINISHED SUCCESSFULLY ===")

if __name__ == "__main__":
    asyncio.run(run_simulation())
