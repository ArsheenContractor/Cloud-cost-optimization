from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import EC2Instance
from app.schemas import EC2InstanceResponse
from app.collector.aws_collector import sync_aws_data

router = APIRouter(prefix="/instances", tags=["AWS Instances"])

@router.get("", response_model=List[EC2InstanceResponse])
def read_instances(db: Session = Depends(get_db)):
    """
    Fetch monitored EC2 instances from the database.
    This performs read-only database query.
    """
    try:
        instances = db.query(EC2Instance).filter(EC2Instance.resource_type == "ec2").all()
        return instances
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database query failure: {str(e)}"
        )

@router.post("/sync", status_code=status.HTTP_200_OK)
def synchronize_instances(db: Session = Depends(get_db)):
    """
    Synchronizes AWS EC2 instances and telemetry metrics to PostgreSQL.
    """
    result = sync_aws_data(db)
    if result.get("status") == "error":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=result.get("error", "AWS synchronization failed")
        )
    return result

