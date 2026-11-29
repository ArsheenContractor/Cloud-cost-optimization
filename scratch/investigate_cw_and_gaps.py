import sys
import os
import boto3
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.config import settings
from app.database import SessionLocal
from app.models import CloudResource, TelemetryMetric, ProcessedMetric

def main():
    db = SessionLocal()
    try:
        session = boto3.Session(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_DEFAULT_REGION
        )
        cw_client = session.client("cloudwatch")
        
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        
        resources = [
            ("i-0c4be6217a0dfbb57", "ec2", "InstanceId", "AWS/EC2", "CPUUtilization"),
            ("i-0238a72b4d3008c6d", "ec2", "InstanceId", "AWS/EC2", "CPUUtilization"),
            ("i-07c687f4ec385abf4", "ec2", "InstanceId", "AWS/EC2", "CPUUtilization"),
            ("s3-demo-bucket-major", "s3", "BucketName", "AWS/S3", "BucketSizeBytes")
        ]
        
        print("="*70)
        print("INVESTIGATION 1: HISTORICAL TELEMETRY GAP HANDLING (REAL AWS DATA)")
        print("="*70)
        
        for res_id, res_type, dim_name, namespace, metric_name in resources:
            # 1. Fetch raw CW datapoints
            extra_dims = [{"Name": "StorageType", "Value": "StandardStorage"}] if res_type == "s3" else None
            dims = [{"Name": dim_name, "Value": res_id}]
            if extra_dims:
                dims.extend(extra_dims)
                
            cw_resp = cw_client.get_metric_statistics(
                Namespace=namespace,
                MetricName=metric_name,
                Dimensions=dims,
                StartTime=start_time,
                EndTime=now,
                Period=3600,
                Statistics=["Average", "Sum"]
            )
            cw_datapoints = cw_resp.get("Datapoints", [])
            cw_datapoints_sorted = sorted(cw_datapoints, key=lambda x: x["Timestamp"])
            cw_timestamps = {dp["Timestamp"].replace(minute=0, second=0, microsecond=0) for dp in cw_datapoints}
            
            # 2. Fetch DB stored TelemetryMetrics
            db_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == res_id,
                TelemetryMetric.metric_name == metric_name
            ).all()
            
            # Count actual CW observation matches vs gap-filled matches
            db_timestamps = [m.timestamp.replace(minute=0, second=0, microsecond=0) for m in db_metrics]
            genuine_obs = [m for m in db_metrics if m.timestamp.replace(minute=0, second=0, microsecond=0) in cw_timestamps]
            gap_filled_obs = [m for m in db_metrics if m.timestamp.replace(minute=0, second=0, microsecond=0) not in cw_timestamps]
            
            print(f"\nResource ID: {res_id} ({res_type.upper()})")
            print(f"  Metric Queried: {metric_name}")
            print(f"  CloudWatch Datapoints Returned: {len(cw_datapoints)}")
            print(f"  Telemetry Metrics Rows Stored in DB: {len(db_metrics)}")
            print(f"  Rows Representing Genuine CW Observations: {len(genuine_obs)}")
            print(f"  Rows Populated by Gap-Filling (Duplicated latest_cpu): {len(gap_filled_obs)}")
            
            if cw_datapoints_sorted:
                print(f"  Earliest CW Datapoint TS: {cw_datapoints_sorted[0]['Timestamp']}")
                print(f"  Latest CW Datapoint TS: {cw_datapoints_sorted[-1]['Timestamp']}")
                print(f"  Sample CW Average: {cw_datapoints_sorted[-1].get('Average')}")
                
        print("\n" + "="*70)
        print("INVESTIGATION 2: CLOUDWATCH NETWORK METRIC STATISTICS (AVERAGE VS SUM)")
        print("="*70)
        
        # Test NetworkIn for EC2 instance i-0238a72b4d3008c6d
        test_inst = "i-0238a72b4d3008c6d"
        net_in_resp = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="NetworkIn",
            Dimensions=[{"Name": "InstanceId", "Value": test_inst}],
            StartTime=start_time,
            EndTime=now,
            Period=3600,
            Statistics=["Average", "Sum"]
        )
        net_in_dps = sorted(net_in_resp.get("Datapoints", []), key=lambda x: x["Timestamp"])
        
        print(f"CloudWatch NetworkIn Query for {test_inst}: {len(net_in_dps)} hourly datapoints returned.")
        if net_in_dps:
            sample_dp = net_in_dps[-1]
            sample_ts = sample_dp["Timestamp"].replace(minute=0, second=0, microsecond=0)
            
            # Fetch stored DB telemetry metric
            db_net = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == test_inst,
                TelemetryMetric.metric_name == "NetworkIn",
                TelemetryMetric.timestamp == sample_ts
            ).first()
            
            print(f"\nComparing Specific Hourly Datapoint at {sample_ts.isoformat()}:")
            print(f"  CloudWatch Returned 'Average': {sample_dp.get('Average')} Bytes")
            print(f"  CloudWatch Returned 'Sum':     {sample_dp.get('Sum')} Bytes ({sample_dp.get('Sum') / (1024**2):.4f} MB)")
            print(f"  Stored in DB telemetry_metrics: {db_net.metric_value if db_net else 'None'} (Currently storing Average)")
            
    finally:
        db.close()

if __name__ == "__main__":
    main()
