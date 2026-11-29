from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.explanation_service import AuditService

router = APIRouter(prefix="/audit", tags=["Audit"])

@router.get("/recommendations/{id}")
def get_recommendation_audit(id: int, db: Session = Depends(get_db)):
    record = AuditService.get_audit_record(db, id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit record not found for recommendation")
    return record
