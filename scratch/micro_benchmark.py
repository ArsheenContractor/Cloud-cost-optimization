import sys
import os
import time
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.database import SessionLocal
from app.config import settings
from app.collector.aws_collector import EC2Collector, S3Collector, LambdaCollector
from app.preprocessing.data_processor import preprocess_raw_telemetry
from app.models import TelemetryMetric, ProcessedMetric, CloudResource

def benchmark():
    db = SessionLocal()
    try:
        print("=== STARTING DETAILED PIPELINE BENCHMARK ===", flush=True)
        
        # 1. Measure AWS Client Session Creation
        t0 = time.perf_counter()
        import boto3
        session = boto3.Session(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_DEFAULT_REGION
        )
        t_session = (time.perf_counter() - t0) * 1000
        print(f"[AWS Boto3 Session Init]: {t_session:.2f} ms", flush=True)
        
        # 2. Benchmark EC2 Collector
        t0 = time.perf_counter()
        ec2_coll = EC2Collector(db, is_mock=False)
        res_ec2 = ec2_coll.sync()
        t_ec2 = (time.perf_counter() - t0) * 1000
        print(f"[EC2 Collector Live Sync]: {t_ec2:.2f} ms | Details: {res_ec2}", flush=True)
        
        # 3. Benchmark S3 Collector
        t0 = time.perf_counter()
        s3_coll = S3Collector(db, is_mock=False)
        res_s3 = s3_coll.sync()
        t_s3 = (time.perf_counter() - t0) * 1000
        print(f"[S3 Collector Live Sync]: {t_s3:.2f} ms | Details: {res_s3}", flush=True)
        
        # 4. Benchmark Lambda Collector
        t0 = time.perf_counter()
        lambda_coll = LambdaCollector(db, is_mock=False)
        res_lambda = lambda_coll.sync()
        t_lambda = (time.perf_counter() - t0) * 1000
        print(f"[Lambda Collector Live Sync]: {t_lambda:.2f} ms | Details: {res_lambda}", flush=True)
        
        # 5. Benchmark Data Preprocessing (Query + Pivot + Upsert)
        t0 = time.perf_counter()
        preprocess_raw_telemetry(db)
        t_pre = (time.perf_counter() - t0) * 1000
        print(f"[Data Preprocessing Stage]: {t_pre:.2f} ms", flush=True)
        
        # 6. Database Stats
        telemetry_count = db.query(TelemetryMetric).count()
        processed_count = db.query(ProcessedMetric).count()
        resource_count = db.query(CloudResource).count()
        print(f"[DB Stats]: Resources={resource_count}, TelemetryRows={telemetry_count}, ProcessedRows={processed_count}", flush=True)
        
    except Exception as e:
        print(f"[ERROR]: {e}", flush=True)
    finally:
        db.close()

if __name__ == "__main__":
    benchmark()
