import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

def parse_interval_to_seconds(interval_str: str) -> int:
    """
    Parses human-readable interval strings like '5m', '15m', '1h', '300s', or '300' to seconds.
    """
    if not interval_str:
        return 300
    s = str(interval_str).strip().lower()
    if s.endswith("s"):
        return int(float(s[:-1]))
    elif s.endswith("m"):
        return int(float(s[:-1]) * 60)
    elif s.endswith("h"):
        return int(float(s[:-1]) * 3600)
    elif s.endswith("d"):
        return int(float(s[:-1]) * 86400)
    else:
        try:
            return int(float(s))
        except ValueError:
            return 300

class Settings:
    # App Settings
    APP_NAME: str = "Cloud Telemetry & Decision Engine API"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    MOCK_MODE: bool = os.getenv("MOCK_MODE", "False").lower() in ("true", "1", "yes")
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))
    
    # PostgreSQL Configuration
    _raw_db_url: str = os.getenv("DATABASE_URL", "").strip()
    _raw_app_db_url: str = os.getenv("APP_DATABASE_URL", "").strip()
    if not _raw_app_db_url and not _raw_db_url:
        raise RuntimeError(
            "CRITICAL CONFIGURATION ERROR: 'APP_DATABASE_URL' (or 'DATABASE_URL') environment variable is missing or empty. "
            "The application will not start without an explicit database connection configuration."
        )
    # In production, require a dedicated least-privilege role; in development, allow local postgres credentials
    if _raw_app_db_url:
        DATABASE_URL: str = _raw_app_db_url
    else:
        if os.getenv("APP_ENV", "development") == "production" and ("postgres:" in _raw_db_url.lower() or "user=postgres" in _raw_db_url.lower()):
            raise RuntimeError(
                "CRITICAL SECURITY ERROR: Application cannot connect as superuser 'postgres' in production. "
                "Configure 'APP_DATABASE_URL' using least-privilege runtime role 'cloud_app_user'."
            )
        DATABASE_URL: str = _raw_db_url
    
    # AWS Configuration
    AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID", "mock_aws_key")
    AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY", "mock_aws_secret")
    AWS_DEFAULT_REGION: str = os.getenv("AWS_DEFAULT_REGION", "us-east-1")

    # Policy Configuration
    @property
    def ALLOWED_REGIONS(self) -> list:
        raw = os.getenv("ALLOWED_REGIONS", "us-east-1,us-west-2")
        return [r.strip() for r in raw.split(",") if r.strip()]

    # Scheduler Configuration
    SCHEDULER_ENABLED: bool = os.getenv("SCHEDULER_ENABLED", "True").lower() in ("true", "1", "yes")

    @property
    def TELEMETRY_COLLECTION_INTERVAL(self) -> str:
        return os.getenv("TELEMETRY_COLLECTION_INTERVAL", "5m")

    @property
    def SCHEDULER_INTERVAL_SECONDS(self) -> int:
        raw_telemetry = os.getenv("TELEMETRY_COLLECTION_INTERVAL")
        if raw_telemetry:
            return parse_interval_to_seconds(raw_telemetry)
        raw_sec = os.getenv("SCHEDULER_INTERVAL_SECONDS")
        if raw_sec:
            return parse_interval_to_seconds(raw_sec)
        return 300
    
    # Confidence Score Guardrail Threshold
    CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.70"))

    @property
    def DECISION_CONFIDENCE_THRESHOLD(self) -> float:
        """
        Consolidated with CONFIDENCE_THRESHOLD for Sprint 10 backward compatibility.
        """
        return self.CONFIDENCE_THRESHOLD

    FEASIBILITY_KEEP_RUNNING: float = float(os.getenv("FEASIBILITY_KEEP_RUNNING", "1.0"))
    FEASIBILITY_MEMORY_DOWNSCALE: float = float(os.getenv("FEASIBILITY_MEMORY_DOWNSCALE", "0.9"))
    FEASIBILITY_S3_IA_TRANSITION: float = float(os.getenv("FEASIBILITY_S3_IA_TRANSITION", "0.85"))
    FEASIBILITY_S3_GLACIER_TRANSITION: float = float(os.getenv("FEASIBILITY_S3_GLACIER_TRANSITION", "0.80"))
    FEASIBILITY_LIFECYCLE_POLICY: float = float(os.getenv("FEASIBILITY_LIFECYCLE_POLICY", "0.75"))
    FEASIBILITY_LAMBDA_CONCURRENCY: float = float(os.getenv("FEASIBILITY_LAMBDA_CONCURRENCY", "0.70"))
    FEASIBILITY_EC2_RESIZE: float = float(os.getenv("FEASIBILITY_EC2_RESIZE", "0.60"))
    FEASIBILITY_EC2_STOP: float = float(os.getenv("FEASIBILITY_EC2_STOP", "0.40"))
    FEASIBILITY_DELETE_FUNCTION: float = float(os.getenv("FEASIBILITY_DELETE_FUNCTION", "0.20"))
    FEASIBILITY_DELETE_BUCKET: float = float(os.getenv("FEASIBILITY_DELETE_BUCKET", "0.10"))

    # Cost-gate threshold (USER-DEFINED placeholder, defaults to 0.0)
    MIN_SAVINGS_THRESHOLD: float = float(os.getenv("MIN_SAVINGS_THRESHOLD", "0.0"))

    # Firebase Configuration
    FIREBASE_CREDENTIALS_PATH: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "")
    FIREBASE_CLIENT_EMAIL: str = os.getenv("FIREBASE_CLIENT_EMAIL", "")
    FIREBASE_PRIVATE_KEY: str = os.getenv("FIREBASE_PRIVATE_KEY", "")

    # Multi-Tenant & Cryptographic Auth Configuration
    DB_SIGNING_KEY: str = os.getenv("DB_SIGNING_KEY", "")
    APP_DATABASE_URL: str = os.getenv("APP_DATABASE_URL", "").strip()
    WORKER_DATABASE_URL: str = os.getenv("WORKER_DATABASE_URL", "").strip()
    ADMIN_DATABASE_URL: str = os.getenv("ADMIN_DATABASE_URL", "").strip()
    DESIGNATED_ADMIN_EMAIL: str = os.getenv("DESIGNATED_ADMIN_EMAIL", "arsheencontractor26@gmail.com")
    PRIMARY_WORKSPACE_ID: str = os.getenv("PRIMARY_WORKSPACE_ID", "ws_primary_finops")
    ADMIN_ENROLLMENT_SECRET: str = os.getenv("ADMIN_ENROLLMENT_SECRET", "")



    def is_aws_mock_mode(self) -> bool:
        return self.MOCK_MODE

settings = Settings()
