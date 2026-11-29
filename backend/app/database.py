from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.config import settings

# 1. Application Engine (used by FastAPI HTTP requests via get_db())
# Enforces cloud_app_user runtime role
app_url = settings.APP_DATABASE_URL or settings.DATABASE_URL
engine = create_engine(app_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 2. Worker Engine (used by background scheduler & telemetry workers)
# Enforces cloud_worker_user runtime role
worker_url = settings.WORKER_DATABASE_URL or app_url
worker_engine = create_engine(worker_url)
WorkerSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=worker_engine)

Base = declarative_base()

# Dependency injector to yield database sessions to endpoints and close them upon response completion
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_worker_db():
    db = WorkerSessionLocal()
    try:
        yield db
    finally:
        db.close()
