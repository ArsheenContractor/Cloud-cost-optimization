from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.config import settings

# In PostgreSQL, we don't need connect_args={"check_same_thread": False} as required by SQLite.
# We create the SQLAlchemy engine using settings.DATABASE_URL
engine = create_engine(settings.DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Dependency injector to yield database sessions to endpoints and close them upon response completion
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
