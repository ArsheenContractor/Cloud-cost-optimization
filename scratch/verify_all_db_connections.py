import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

# Load dotenv explicitly from backend/.env
from dotenv import load_dotenv
backend_env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", ".env"))
load_dotenv(backend_env_path, override=True)

from sqlalchemy import create_engine, text
from app.config import settings

def inspect_db(name: str, url: str):
    print(f"\n=================== INSPECTING CONNECTION: {name} ===================")
    print(f"DATABASE_URL String: {url}")
    try:
        engine = create_engine(url)
        with engine.connect() as conn:
            host = engine.url.host or "localhost"
            port = engine.url.port or 5432
            dbname = engine.url.database
            
            curr_db = conn.execute(text("SELECT current_database();")).scalar()
            version = conn.execute(text("SELECT version();")).scalar()
            schema = conn.execute(text("SELECT current_schema();")).scalar()
            
            count = conn.execute(text("SELECT COUNT(*) FROM telemetry_metrics;")).scalar()
            max_ts = conn.execute(text("SELECT MAX(timestamp) FROM telemetry_metrics;")).scalar()
            
            print(f"  - Host: {host}")
            print(f"  - Port: {port}")
            print(f"  - Database Name: {dbname}")
            print(f"  - current_database(): {curr_db}")
            print(f"  - Schema: {schema}")
            print(f"  - PostgreSQL Version: {version[:50]}...")
            print(f"  - Total Row Count in telemetry_metrics: {count}")
            print(f"  - MAX(timestamp) in telemetry_metrics: {max_ts}")
    except Exception as e:
        print(f"  - Failed to inspect {name}: {e}")

if __name__ == "__main__":
    print(f"Loaded .env from: {backend_env_path}")
    print(f"settings.DATABASE_URL: {settings.DATABASE_URL}")
    
    inspect_db("ENV_CONFIGURED (cloud_cost_platform)", os.getenv("DATABASE_URL"))
    inspect_db("FALLBACK_HARDCODED (cloud_optimizer)", "postgresql://postgres:postgres@localhost:5432/cloud_optimizer")
