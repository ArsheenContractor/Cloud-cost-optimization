from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import EC2Instance
from app.schemas import EC2InstanceResponse
from app.mock_services import get_mock_instances

router = APIRouter(prefix="/instances", tags=["AWS Instances"])

@router.get("", response_model=List[EC2InstanceResponse])
def read_instances(db: Session = Depends(get_db)):
    """
    Fetch monitored EC2 instances from the database.
    If database is offline or empty, falls back to mock telemetry instances.
    """
    try:
        instances = db.query(EC2Instance).all()
        if not instances:
            # Database is online but empty, return mock data for initial dashboard state
            return get_mock_instances()
        return instances
    except Exception:
        # Fallback to mock service if DB is offline (e.g. Phase 1 local mode)
        return get_mock_instances()
