import sys
import os
import boto3
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.config import settings
from app.database import SessionLocal
from app.models import CloudResource

def main():
    session = boto3.Session(
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_DEFAULT_REGION
    )
    ec2_client = session.client("ec2")
    cw_client = session.client("cloudwatch")
    
    # 1. Inspect EC2 Instance Launch Times and DescribeInstance Details
    resp = ec2_client.describe_instances()
    instances = []
    for r in resp.get("Reservations", []):
        for inst in r.get("Instances", []):
            instances.append(inst)
            
    print("="*70)
    print("TASK 1 INVESTIGATION: EC2 LAUNCH TIME & CLOUDWATCH DATAPOINT COUNT")
    print("="*70)
    
    now = datetime.now(timezone.utc)
    start_24h = now - timedelta(hours=24)
    start_7d = now - timedelta(days=7)
    
    for inst in instances:
        inst_id = inst["InstanceId"]
        launch_time = inst.get("LaunchTime")
        monitoring_state = inst.get("Monitoring", {}).get("State")
        state = inst["State"]["Name"]
        
        print(f"\nResource ID: {inst_id}")
        print(f"  State: {state} | Instance Type: {inst['InstanceType']} | Monitoring: {monitoring_state}")
        print(f"  Launch Time (UTC): {launch_time}")
        if launch_time:
            hours_since_launch = (now - launch_time).total_seconds() / 3600.0
            print(f"  Hours Since Launch: {hours_since_launch:.2f} hours")
            
        # Test 1: Standard 24h query (Period=3600)
        cw_24h_3600 = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
            StartTime=start_24h,
            EndTime=now,
            Period=3600,
            Statistics=["Average"]
        ).get("Datapoints", [])
        
        # Test 2: Standard 24h query (Period=300 - 5min basic monitoring samples)
        cw_24h_300 = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
            StartTime=start_24h,
            EndTime=now,
            Period=300,
            Statistics=["Average"]
        ).get("Datapoints", [])
        
        # Test 3: 7-day query (Period=3600)
        cw_7d_3600 = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
            StartTime=start_7d,
            EndTime=now,
            Period=3600,
            Statistics=["Average"]
        ).get("Datapoints", [])
        
        print(f"  CloudWatch Datapoints Returned (24h, Period=3600s): {len(cw_24h_3600)}")
        print(f"  CloudWatch Datapoints Returned (24h, Period=300s):  {len(cw_24h_300)}")
        print(f"  CloudWatch Datapoints Returned (7d,  Period=3600s): {len(cw_7d_3600)}")

    print("\n" + "="*70)
    print("TASK 2 INVESTIGATION: REAL AWS NETWORK TRAFFIC OBSERVED & THRESHOLD JUSTIFICATION")
    print("="*70)
    
    for inst in instances:
        inst_id = inst["InstanceId"]
        
        # Query 24h NetworkIn Sum
        net_in_dps = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="NetworkIn",
            Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
            StartTime=start_24h,
            EndTime=now,
            Period=3600,
            Statistics=["Sum"]
        ).get("Datapoints", [])
        
        # Query 24h NetworkOut Sum
        net_out_dps = cw_client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="NetworkOut",
            Dimensions=[{"Name": "InstanceId", "Value": inst_id}],
            StartTime=start_24h,
            EndTime=now,
            Period=3600,
            Statistics=["Sum"]
        ).get("Datapoints", [])
        
        total_net_in_bytes = sum(dp["Sum"] for dp in net_in_dps)
        total_net_out_bytes = sum(dp["Sum"] for dp in net_out_dps)
        total_net_bytes = total_net_in_bytes + total_net_out_bytes
        total_net_mb = total_net_bytes / (1024.0 * 1024.0)
        
        avg_hourly_mb = (total_net_mb / len(net_in_dps)) if net_in_dps else 0.0
        extrapolated_24h_mb = avg_hourly_mb * 24.0
        
        print(f"\nResource ID: {inst_id}")
        print(f"  Datapoints Observed: {len(net_in_dps)} hours")
        print(f"  Observed Total NetworkIn:  {total_net_in_bytes:,.0f} Bytes ({total_net_in_bytes / (1024**2):.4f} MB)")
        print(f"  Observed Total NetworkOut: {total_net_out_bytes:,.0f} Bytes ({total_net_out_bytes / (1024**2):.4f} MB)")
        print(f"  Combined Total Network Volume: {total_net_mb:.4f} MB")
        print(f"  Hourly Average Throughput: {avg_hourly_mb:.4f} MB/hr")
        print(f"  Extrapolated 24h Total Throughput: {extrapolated_24h_mb:.4f} MB/day")

if __name__ == "__main__":
    main()
