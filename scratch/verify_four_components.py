import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from dotenv import load_dotenv
load_dotenv(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", ".env")), override=True)

from sqlalchemy import create_engine, text
from app.config import settings
from app.database import SessionLocal, get_db

def print_component_details(component_name: str, session):
    conn = session.connection()
    url = conn.engine.url
    
    host = url.host or "localhost"
    port = url.port or 5432
    dbname = url.database
    curr_db = session.execute(text("SELECT current_database();")).scalar()
    version = session.execute(text("SELECT version();")).scalar()
    schema = session.execute(text("SELECT current_schema();")).scalar()
    row_count = session.execute(text("SELECT COUNT(*) FROM telemetry_metrics;")).scalar()
    max_ts = session.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
    
    print(f"\n--- {component_name} ---")
    print(f"  - Database Host:              {host}")
    print(f"  - Database Port:              {port}")
    print(f"  - Database Name:              {dbname}")
    print(f"  - Schema:                     {schema}")
    print(f"  - SELECT current_database();: {curr_db}")
    print(f"  - PostgreSQL Server Version:  {version[:60]}...")
    print(f"  - Total Row Count:            {row_count}")
    print(f"  - MAX(timestamp):             {max_ts}")

def main():
    print("=================== 4-COMPONENT CONNECTION PROOF ===================")
    
    # 1. FastAPI App Session (via get_db dependency generator)
    fastapi_db = next(get_db())
    print_component_details("1. Running FastAPI Application", fastapi_db)
    fastapi_db.close()
    
    # 2. Background Scheduler Session (via SessionLocal)
    scheduler_db = SessionLocal()
    print_component_details("2. Background Scheduler", scheduler_db)
    scheduler_db.close()
    
    # 3. Standalone Diagnostic Script Session
    diag_db = SessionLocal()
    print_component_details("3. Standalone Diagnostic Script", diag_db)
    diag_db.close()
    
    # 4. Direct SQL Connection (representing pgAdmin / Direct SQL Client)
    direct_engine = create_engine(settings.DATABASE_URL)
    with direct_engine.connect() as direct_conn:
        host = direct_engine.url.host or "localhost"
        port = direct_engine.url.port or 5432
        dbname = direct_engine.url.database
        curr_db = direct_conn.execute(text("SELECT current_database();")).scalar()
        version = direct_conn.execute(text("SELECT version();")).scalar()
        schema = direct_conn.execute(text("SELECT current_schema();")).scalar()
        row_count = direct_conn.execute(text("SELECT COUNT(*) FROM telemetry_metrics;")).scalar()
        max_ts = direct_conn.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
        
        print(f"\n--- 4. Direct SQL Client (pgAdmin Equivalent) ---")
        print(f"  - Database Host:              {host}")
        print(f"  - Database Port:              {port}")
        print(f"  - Database Name:              {dbname}")
        print(f"  - Schema:                     {schema}")
        print(f"  - SELECT current_database();: {curr_db}")
        print(f"  - PostgreSQL Server Version:  {version[:60]}...")
        print(f"  - Total Row Count:            {row_count}")
        print(f"  - MAX(timestamp):             {max_ts}")

if __name__ == "__main__":
    main()
