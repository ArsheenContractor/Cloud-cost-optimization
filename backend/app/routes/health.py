from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.database import get_db
from app.config import settings

router = APIRouter()

@router.get("/health")
def check_health(db: Session = Depends(get_db)):
    health_status = {
        "status": "healthy",
        "database": {"status": "unhealthy", "error": None},
        "aws": {"status": "unhealthy", "error": None}
    }

    # 1. Test database connection
    try:
        db.execute(text("SELECT 1"))
        health_status["database"]["status"] = "connected"
    except Exception as e:
        health_status["status"] = "degraded"
        health_status["database"]["status"] = "disconnected"
        health_status["database"]["error"] = str(e)

    # 2. Test AWS boto3 configuration
    try:
        # If credentials are mock values, flag as configured but in mockup state
        if settings.AWS_ACCESS_KEY_ID == "mock_aws_key":
            health_status["aws"]["status"] = "mock_mode"
            health_status["aws"]["error"] = "Using default mock credentials from config"
        else:
            # Attempt to instantiate a boto3 STS client to check credentials validation
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            sts = session.client("sts")
            sts.get_caller_identity()
            health_status["aws"]["status"] = "connected"
    except (BotoCoreError, ClientError) as e:
        health_status["status"] = "degraded"
        health_status["aws"]["status"] = "error"
        health_status["aws"]["error"] = str(e)
    except Exception as e:
        health_status["status"] = "degraded"
        health_status["aws"]["status"] = "error"
        health_status["aws"]["error"] = f"General failure: {str(e)}"

    return health_status
