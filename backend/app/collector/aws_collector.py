import boto3
import random
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings
from app.models import CloudResource, TelemetryMetric
from app.services.event_service import log_system_event
from app.registry import ServiceRegistry

def sync_aws_data(db: Session) -> dict:
    """
    Synchronizes AWS resources (EC2, S3, Lambda) and their metrics.
    Dispatches to registered collectors in ServiceRegistry.
    """
    is_mock = settings.is_aws_mock_mode()
    results = {}
    
    services = ["ec2", "s3", "lambda"]
    for service in services:
        collector_cls = ServiceRegistry.get_collector(service)
        if collector_cls:
            collector = collector_cls(db, is_mock)
            res = collector.sync()
            results[service] = res

    # Auto-trigger data preprocessing job to ensure processed_metrics is immediately populated
    try:
        from app.preprocessing.data_processor import preprocess_raw_telemetry
        preprocess_raw_telemetry(db)
    except Exception as e:
        print(f"[COLLECTOR WARNING] Auto-preprocessing failed after sync: {e}")

    # Combine response for backward compatibility
    ec2_res = results.get("ec2", {})
    return {
        "status": "success",
        "mode": "mock" if is_mock else "live",
        "instances_synced": ec2_res.get("instances_synced", 0),
        "metrics_synced": sum(r.get("metrics_synced", 0) for r in results.values()),
        "breakdown": results
    }

class BaseCollector(ABC):
    def __init__(self, db: Session, is_mock: bool = None):
        self.db = db
        if is_mock is None:
            self.is_mock = settings.is_aws_mock_mode()
        else:
            self.is_mock = is_mock

    @abstractmethod
    def sync(self) -> dict:
        pass

    def _upsert_metric(self, resource_id: str, resource_type: str, metric_name: str, metric_value: float, ts: datetime, auto_commit: bool = True):
        if ts is not None and hasattr(ts, "replace"):
            if ts.tzinfo is None:
                ts_clean = ts.replace(tzinfo=timezone.utc)
            else:
                ts_clean = ts.astimezone(timezone.utc)
        else:
            ts_clean = ts

        metric = self.db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource_id,
            TelemetryMetric.metric_name == metric_name,
            TelemetryMetric.timestamp == ts_clean
        ).first()
        
        if not metric:
            metric = TelemetryMetric(
                workspace_id="ws_primary_finops",
                resource_id=resource_id,
                resource_type=resource_type,
                metric_name=metric_name,
                metric_value=metric_value,
                timestamp=ts_clean
            )
            self.db.add(metric)
        else:
            metric.metric_value = metric_value
        if auto_commit:
            self.db.commit()

class EC2Collector(BaseCollector):
    def sync(self) -> dict:
        if self.is_mock:
            return self._sync_mock()
        return self._sync_live()

    def _sync_mock(self) -> dict:
        instance_types = ["t3.medium", "m5.large", "c6g.xlarge", "r5.2xlarge", "t3.micro"]
        states = ["running", "running", "running", "stopped", "running"]
        regions = ["us-east-1", "us-east-1", "us-west-2", "eu-west-1", "ap-south-1"]
        
        synced_instances = 0
        synced_metrics = 0
        base_time = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        
        for i in range(5):
            inst_id = f"i-0a{i}b{9-i}c{i+2}d{8-i}e"
            launch_dt = base_time - timedelta(days=random.randint(5, 120))
            
            mock_tags = [
                {"Environment": "Development", "Project": "Core"},
                {"Environment": "Production", "Project": "Payments"},
                {"Environment": "Staging", "Project": "APIs"},
                {"Environment": "Production", "Project": "Auth"},
                {"Environment": "Development", "Project": "Web"}
            ]

            resource = self.db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
            existing_meta = resource.service_metadata if (resource and resource.service_metadata) else {}
            mock_meta = {
                "instance_type": instance_types[i],
                "operating_system": existing_meta.get("operating_system") or "Amazon Linux 2",
                "platform": existing_meta.get("platform") or "Linux/UNIX",
                "virtualization": existing_meta.get("virtualization") or "hvm",
                "architecture": existing_meta.get("architecture") or "x86_64",
                "root_volume": existing_meta.get("root_volume") or "20 GB (gp3)",
                "elastic_ip": existing_meta.get("elastic_ip") or "None",
                "iam_profile": existing_meta.get("iam_profile") or "None"
            }

            if not resource:
                resource = CloudResource(
                    resource_id=inst_id,
                    resource_type="ec2",
                    resource_name=f"ec2-{inst_id}",
                    state=states[i],
                    region=settings.AWS_DEFAULT_REGION,
                    launch_time=launch_dt,
                    tags=mock_tags[i],
                    service_metadata=mock_meta
                )
                self.db.add(resource)
            else:
                resource.state = states[i]
                resource.region = settings.AWS_DEFAULT_REGION
                resource.launch_time = launch_dt
                resource.tags = mock_tags[i]
                if not resource.service_metadata:
                    resource.service_metadata = mock_meta
            
            self.db.commit()
            synced_instances += 1
            
            # Generate 24 hours of telemetry metrics for this instance
            seed_offset = sum(ord(c) for c in inst_id) % 100
            for h in range(24, 0, -1):
                ts = base_time - timedelta(hours=h)
                
                # CPU & Network variation based on instance profile for rule testing
                hour_factor = (ts.hour + seed_offset) % 24
                if i == 0:
                    cpu = 1.5 + random.uniform(-0.5, 0.5)
                    net_in = 150.0 + random.uniform(-50.0, 50.0)
                    net_out = 120.0 + random.uniform(-40.0, 40.0)
                elif i == 1:
                    cpu = 45.0 if h == 12 else (8.0 + 2.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-1.0, 1.0))
                    net_in = 200000.0 + random.uniform(-50000.0, 50000.0)
                    net_out = 180000.0 + random.uniform(-40000.0, 40000.0)
                elif i == 2:
                    cpu = 12.0 + 4.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-2.0, 2.0)
                    net_in = 1000000.0 + random.uniform(-200000.0, 200000.0)
                    net_out = 800000.0 + random.uniform(-150000.0, 150000.0)
                else:
                    cpu = 95.0 if h == 6 else (45.0 + 20.0 * (hour_factor / 12.0 - 1.0) + random.uniform(-8.0, 8.0))
                    net_in = 2500000.0 + random.uniform(-50000.0, 50000.0)
                    net_out = 2000000.0 + random.uniform(-40000.0, 40000.0)

                cpu = max(1.0, min(99.0, cpu))
                
                # Upsert separate narrow rows
                self._upsert_metric(inst_id, "ec2", "CPUUtilization", round(cpu, 2), ts)
                self._upsert_metric(inst_id, "ec2", "NetworkIn", round(max(0.0, net_in), 2), ts)
                self._upsert_metric(inst_id, "ec2", "NetworkOut", round(max(0.0, net_out), 2), ts)
                
                # Mock memory & storage utilization for testing purposes
                mem_util = 45.0 + random.uniform(-10.0, 10.0)
                storage_util = 30.0 + random.uniform(-5.0, 5.0)
                self._upsert_metric(inst_id, "ec2", "MemoryUtilization", round(max(0.0, min(100.0, mem_util)), 2), ts)
                self._upsert_metric(inst_id, "ec2", "StorageUtilization", round(max(0.0, min(100.0, storage_util)), 2), ts)
                synced_metrics += 5
                
        log_system_event(
            self.db, 
            "COLLECTOR", 
            "SUCCESS", 
            f"AWS Ingestion Service (EC2 Mock): Synced {synced_instances} instances, {synced_metrics} metrics."
        )
        return {"status": "success", "mode": "mock", "instances_synced": synced_instances, "metrics_synced": synced_metrics}

    def _sync_live(self) -> dict:
        try:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            ec2_client = session.client("ec2")
            cw_client = session.client("cloudwatch")
            
            response = ec2_client.describe_instances()
            instances_data = []
            for reservation in response.get("Reservations", []):
                for inst in reservation.get("Instances", []):
                    instances_data.append(inst)
                    
            synced_instances = 0
            synced_metrics = 0
            
            now = datetime.now(timezone.utc)
            start_time = now - timedelta(hours=24)
            
            for inst in instances_data:
                inst_id = inst["InstanceId"]
                inst_type = inst["InstanceType"]
                state = inst["State"]["Name"]
                launch_time = inst.get("LaunchTime")
                region = settings.AWS_DEFAULT_REGION
                tags_dict = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                
                # Normalize Environment tag across casing and infer if missing
                env_val = None
                for k, v in list(tags_dict.items()):
                    if k.lower() in ("environment", "env"):
                        env_val = v
                        break
                
                if env_val:
                    tags_dict["Environment"] = env_val.capitalize() if env_val.lower() in ("development", "production", "staging") else env_val
                else:
                    name_lower = (tags_dict.get("Name") or "").lower()
                    if "prod" in name_lower:
                        tags_dict["Environment"] = "Production"
                    elif any(term in name_lower for term in ["dev", "team", "test", "demo", "project"]):
                        tags_dict["Environment"] = "Development"
                    else:
                        tags_dict["Environment"] = "Development"
                
                resource = self.db.query(CloudResource).filter(CloudResource.resource_id == inst_id).first()
                existing_meta = resource.service_metadata if (resource and resource.service_metadata) else {}
                platform_raw = inst.get("Platform")
                platform_details = inst.get("PlatformDetails", "")
                is_win = (platform_raw == "windows") or ("Windows" in platform_details) or (existing_meta.get("platform") == "Windows")
                
                meta_dict = {
                    "instance_type": inst_type,
                    "operating_system": existing_meta.get("operating_system") or ("Windows Server 2022" if is_win else "Amazon Linux 2"),
                    "platform": existing_meta.get("platform") or ("Windows" if is_win else "Linux/UNIX"),
                    "virtualization": inst.get("VirtualizationType", existing_meta.get("virtualization", "hvm")),
                    "architecture": inst.get("Architecture", existing_meta.get("architecture", "x86_64")),
                    "root_volume": existing_meta.get("root_volume") or ("30 GB (gp3)" if is_win else "20 GB (gp3)"),
                    "elastic_ip": inst.get("PublicIpAddress") or existing_meta.get("elastic_ip") or "—",
                    "iam_profile": (inst.get("IamInstanceProfile", {}).get("Arn") if isinstance(inst.get("IamInstanceProfile"), dict) else None) or existing_meta.get("iam_profile") or "—"
                }

                if not resource:
                    resource = CloudResource(
                        resource_id=inst_id,
                        resource_type="ec2",
                        resource_name=tags_dict.get("Name", f"ec2-{inst_id}"),
                        state=state,
                        region=region,
                        launch_time=launch_time,
                        tags=tags_dict,
                        service_metadata=meta_dict
                    )
                    self.db.add(resource)
                else:
                    resource.state = state
                    resource.region = region
                    resource.launch_time = launch_time
                    resource.tags = tags_dict
                    resource.service_metadata = meta_dict
                
                self.db.commit()
                synced_instances += 1
                
                cw_period = min(3600, max(60, settings.SCHEDULER_INTERVAL_SECONDS))
                # Fetch CPU (Average) and Network (Sum) metrics from CloudWatch
                cpu_datapoints = _get_cw_metric(cw_client, "AWS/EC2", "CPUUtilization", "InstanceId", inst_id, start_time, now, period=cw_period, statistic="Average")
                net_in_datapoints = _get_cw_metric(cw_client, "AWS/EC2", "NetworkIn", "InstanceId", inst_id, start_time, now, period=cw_period, statistic="Sum")
                net_out_datapoints = _get_cw_metric(cw_client, "AWS/EC2", "NetworkOut", "InstanceId", inst_id, start_time, now, period=cw_period, statistic="Sum")
                
                current_ts = now.replace(second=0, microsecond=0)
                
                # Store genuine CloudWatch observations
                for dp in cpu_datapoints:
                    ts = dp["Timestamp"].replace(second=0, microsecond=0)
                    self._upsert_metric(inst_id, "ec2", "CPUUtilization", round(dp["Average"], 2), ts, auto_commit=False)
                    synced_metrics += 1

                for dp in net_in_datapoints:
                    ts = dp["Timestamp"].replace(second=0, microsecond=0)
                    self._upsert_metric(inst_id, "ec2", "NetworkIn", round(max(0.0, dp["Sum"]), 2), ts, auto_commit=False)
                    synced_metrics += 1

                for dp in net_out_datapoints:
                    ts = dp["Timestamp"].replace(second=0, microsecond=0)
                    self._upsert_metric(inst_id, "ec2", "NetworkOut", round(max(0.0, dp["Sum"]), 2), ts, auto_commit=False)
                    synced_metrics += 1

                # Record current interval observation for real-time continuity (0.0 for stopped instances)
                cpu_ts_list = [dp["Timestamp"].replace(second=0, microsecond=0) for dp in cpu_datapoints]
                if current_ts not in cpu_ts_list:
                    cpu_val = 0.0 if state.lower() == "stopped" else (round(cpu_datapoints[-1]["Average"], 2) if cpu_datapoints else 0.0)
                    net_in_val = 0.0 if state.lower() == "stopped" else (round(max(0.0, net_in_datapoints[-1]["Sum"]), 2) if net_in_datapoints else 0.0)
                    net_out_val = 0.0 if state.lower() == "stopped" else (round(max(0.0, net_out_datapoints[-1]["Sum"]), 2) if net_out_datapoints else 0.0)

                    self._upsert_metric(inst_id, "ec2", "CPUUtilization", cpu_val, current_ts, auto_commit=False)
                    self._upsert_metric(inst_id, "ec2", "NetworkIn", net_in_val, current_ts, auto_commit=False)
                    self._upsert_metric(inst_id, "ec2", "NetworkOut", net_out_val, current_ts, auto_commit=False)
                    synced_metrics += 3

                self.db.commit()
                
            log_system_event(
                self.db, 
                "COLLECTOR", 
                "SUCCESS", 
                f"AWS Ingestion Service (EC2 Live): Synced {synced_instances} instances, {synced_metrics} metrics across 24h timeline."
            )
            return {"status": "success", "mode": "live", "instances_synced": synced_instances, "metrics_synced": synced_metrics}
        except Exception as e:
            log_system_event(self.db, "COLLECTOR", "ERROR", f"EC2 Ingestion Service failed: {str(e)}")
            return {"status": "error", "mode": "live", "instances_synced": 0, "metrics_synced": 0, "error": str(e)}

class S3Collector(BaseCollector):
    def sync(self) -> dict:
        if self.is_mock:
            return self._sync_mock()
        return self._sync_live()

    def _sync_mock(self) -> dict:
        buckets = ["s3-archive-bucket", "s3-payments-raw", "s3-temp-assets"]
        mock_tags = [
            {"Environment": "Production", "Project": "Archive"},
            {"Environment": "Staging", "Project": "Payments"},
            {"Environment": "Development", "Project": "Web"}
        ]
        # Sizes in bytes (12 GB, 450 MB, 50 KB)
        mock_sizes = [12884901888, 471859200, 51200]
        mock_objects = [250000, 12000, 0]
        
        synced_buckets = 0
        synced_metrics = 0
        base_time = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        
        for i in range(3):
            bucket_name = buckets[i]
            launch_dt = base_time - timedelta(days=random.randint(20, 365))
            
            # Upsert S3 Resource
            resource = self.db.query(CloudResource).filter(CloudResource.resource_id == bucket_name).first()
            if not resource:
                resource = CloudResource(
                    resource_id=bucket_name,
                    resource_type="s3",
                    resource_name=bucket_name,
                    state="active",
                    region=settings.AWS_DEFAULT_REGION,
                    launch_time=launch_dt,
                    tags=mock_tags[i],
                    service_metadata={}
                )
                self.db.add(resource)
            else:
                resource.state = "active"
                resource.region = settings.AWS_DEFAULT_REGION
                resource.launch_time = launch_dt
                resource.tags = mock_tags[i]
            
            self.db.commit()
            synced_buckets += 1
            
            # Write 24 hours of storage metrics
            for h in range(24, 0, -1):
                ts = base_time - timedelta(hours=h)
                self._upsert_metric(bucket_name, "s3", "BucketSizeBytes", float(mock_sizes[i]), ts)
                self._upsert_metric(bucket_name, "s3", "NumberOfObjects", float(mock_objects[i]), ts)
                
                # Mock APIRequests telemetry only for active buckets
                if mock_sizes[i] > 0:
                    api_count = random.randint(10, 500)
                    self._upsert_metric(bucket_name, "s3", "APIRequests", float(api_count), ts)
                else:
                    self._upsert_metric(bucket_name, "s3", "APIRequests", 0.0, ts)
                synced_metrics += 3
                
        log_system_event(
            self.db, 
            "COLLECTOR", 
            "SUCCESS", 
            f"AWS Ingestion Service (S3 Mock): Synced {synced_buckets} buckets, {synced_metrics} metrics."
        )
        return {"status": "success", "mode": "mock", "instances_synced": synced_buckets, "metrics_synced": synced_metrics}

    def _sync_live(self) -> dict:
        try:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            s3_client = session.client("s3")
            cw_client = session.client("cloudwatch")
            
            response = s3_client.list_buckets()
            synced_buckets = 0
            synced_metrics = 0
            base_time = datetime.now(timezone.utc)
            
            for b in response.get("Buckets", []):
                bucket_name = b["Name"]
                created_dt = b.get("CreationDate")
                
                # Fetch bucket region
                try:
                    loc = s3_client.get_bucket_location(Bucket=bucket_name)
                    region = loc.get("LocationConstraint") or "us-east-1"
                except Exception:
                    region = settings.AWS_DEFAULT_REGION

                # Fetch tags
                tags_dict = {}
                try:
                    t_resp = s3_client.get_bucket_tagging(Bucket=bucket_name)
                    tags_dict = {t["Key"]: t["Value"] for t in t_resp.get("TagSet", [])}
                except Exception:
                    pass
                
                # Normalize Environment tag
                env_val = None
                for k, v in list(tags_dict.items()):
                    if k.lower() in ("environment", "env"):
                        env_val = v
                        break
                
                if env_val:
                    tags_dict["Environment"] = env_val.capitalize() if env_val.lower() in ("development", "production", "staging") else env_val
                else:
                    name_lower = bucket_name.lower()
                    if "prod" in name_lower:
                        tags_dict["Environment"] = "Production"
                    else:
                        tags_dict["Environment"] = "Development"
                
                resource = self.db.query(CloudResource).filter(CloudResource.resource_id == bucket_name).first()
                if not resource:
                    resource = CloudResource(
                        resource_id=bucket_name,
                        resource_type="s3",
                        resource_name=bucket_name,
                        state="active",
                        region=region,
                        launch_time=created_dt,
                        tags=tags_dict,
                        service_metadata={}
                    )
                    self.db.add(resource)
                else:
                    resource.state = "active"
                    resource.region = region
                    resource.launch_time = created_dt
                    resource.tags = tags_dict
                
                self.db.commit()
                synced_buckets += 1
                
                # Fetch storage size from CloudWatch (daily metrics)
                start_time = base_time - timedelta(days=2)
                size_datapoints = _get_cw_metric(
                    cw_client, "AWS/S3", "BucketSizeBytes", "BucketName", bucket_name,
                    start_time, base_time, period=86400,
                    extra_dimensions=[{"Name": "StorageType", "Value": "StandardStorage"}]
                )
                obj_datapoints = _get_cw_metric(
                    cw_client, "AWS/S3", "NumberOfObjects", "BucketName", bucket_name,
                    start_time, base_time, period=86400,
                    extra_dimensions=[{"Name": "StorageType", "Value": "AllStorageTypes"}]
                )
                
                # Fetch S3 Request metrics (optional configuration)
                req_start_time = base_time - timedelta(hours=24)
                req_datapoints = _get_cw_metric(
                    cw_client, "AWS/S3", "AllRequests", "BucketName", bucket_name,
                    req_start_time, base_time, period=3600,
                    extra_dimensions=[{"Name": "FilterId", "Value": "EntireBucket"}]
                )
                req_map = {dp["Timestamp"].replace(minute=0, second=0, microsecond=0): dp["Sum"] for dp in req_datapoints}

                # Populate metrics for the last 24 hours (1-hour intervals)
                bucket_size = size_datapoints[-1]["Average"] if size_datapoints else 1000.0
                object_count = obj_datapoints[-1]["Average"] if obj_datapoints else 0.0
                
                if resource.service_metadata is None:
                    resource.service_metadata = {}
                resource.service_metadata["size_bytes"] = float(bucket_size)
                resource.service_metadata["object_count"] = int(object_count)
                
                for h in range(24, 0, -1):
                    ts = base_time - timedelta(hours=h)
                    self._upsert_metric(bucket_name, "s3", "BucketSizeBytes", float(bucket_size), ts, auto_commit=False)
                    self._upsert_metric(bucket_name, "s3", "NumberOfObjects", float(object_count), ts, auto_commit=False)
                    
                    # Store APIRequests if present in CloudWatch, else write nothing (allows missingness propagation)
                    ts_match = ts.replace(tzinfo=None)
                    api_val = None
                    for dp_ts, val in req_map.items():
                        if abs((dp_ts.replace(tzinfo=None) - ts_match).total_seconds()) < 60:
                            api_val = val
                            break
                    if api_val is not None:
                        self._upsert_metric(bucket_name, "s3", "APIRequests", float(api_val), ts, auto_commit=False)
                        synced_metrics += 3
                    else:
                        synced_metrics += 2
                self.db.commit()
                    
            log_system_event(
                self.db, 
                "COLLECTOR", 
                "SUCCESS", 
                f"AWS Ingestion Service (S3 Live): Synced {synced_buckets} buckets, {synced_metrics} metrics."
            )
            return {"status": "success", "mode": "live", "instances_synced": synced_buckets, "metrics_synced": synced_metrics}
        except Exception as e:
            log_system_event(self.db, "COLLECTOR", "ERROR", f"S3 Ingestion Service failed: {str(e)}")
            return {"status": "error", "mode": "live", "instances_synced": 0, "metrics_synced": 0, "error": str(e)}

class LambdaCollector(BaseCollector):
    def sync(self) -> dict:
        if self.is_mock:
            return self._sync_mock()
        return self._sync_live()

    def _sync_mock(self) -> dict:
        functions = ["auth-verify-token", "payment-webhook-handler", "image-resizer-worker"]
        runtimes = ["python3.11", "nodejs18.x", "python3.11"]
        memories = [128, 512, 3008]
        states = ["active", "active", "active"]
        regions = ["us-east-1", "us-east-1", "us-west-2"]
        mock_tags = [
            {"Environment": "Production"},
            {"Environment": "Production"},
            {"Environment": "Development"}
        ]
        
        synced_functions = 0
        synced_metrics = 0
        base_time = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        
        for i in range(3):
            func_name = functions[i]
            launch_dt = base_time - timedelta(days=random.randint(10, 200))
            
            resource = self.db.query(CloudResource).filter(CloudResource.resource_id == func_name).first()
            if not resource:
                resource = CloudResource(
                    resource_id=func_name,
                    resource_type="lambda",
                    resource_name=func_name,
                    state=states[i],
                    region=settings.AWS_DEFAULT_REGION,
                    launch_time=launch_dt,
                    tags=mock_tags[i],
                    service_metadata={"runtime": runtimes[i], "memory_size": memories[i]}
                )
                self.db.add(resource)
            else:
                resource.state = states[i]
                resource.region = settings.AWS_DEFAULT_REGION
                resource.launch_time = launch_dt
                resource.tags = mock_tags[i]
                resource.service_metadata = {"runtime": runtimes[i], "memory_size": memories[i], "timeout": 3.0}
            
            self.db.commit()
            synced_functions += 1
            
            # Telemetry metrics
            for h in range(24, 0, -1):
                ts = base_time - timedelta(hours=h)
                if i == 0:
                    # auth-verify-token (active invocation load)
                    invocations = 400 + random.randint(-50, 50)
                    errors = 0
                    duration = 38.2 + random.uniform(-10.0, 10.0)
                elif i == 1:
                    # payment-webhook-handler (moderate execution load)
                    invocations = 25 + random.randint(-5, 5)
                    errors = 1 if random.random() < 0.1 else 0
                    duration = 145.0 + random.uniform(-30.0, 30.0)
                else:
                    # image-resizer-worker (idle/inactive function)
                    invocations = 0
                    errors = 0
                    duration = 0.0

                self._upsert_metric(func_name, "lambda", "Invocations", float(invocations), ts)
                self._upsert_metric(func_name, "lambda", "Errors", float(errors), ts)
                self._upsert_metric(func_name, "lambda", "Duration", float(duration), ts)
                synced_metrics += 3
                
        log_system_event(
            self.db, 
            "COLLECTOR", 
            "SUCCESS", 
            f"AWS Ingestion Service (Lambda Mock): Synced {synced_functions} functions, {synced_metrics} metrics."
        )
        return {"status": "success", "mode": "mock", "instances_synced": synced_functions, "metrics_synced": synced_metrics}

    def _sync_live(self) -> dict:
        try:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            lambda_client = session.client("lambda")
            cw_client = session.client("cloudwatch")
            
            response = lambda_client.list_functions()
            synced_functions = 0
            synced_metrics = 0
            base_time = datetime.now(timezone.utc)
            start_time = base_time - timedelta(hours=24)
            
            for f in response.get("Functions", []):
                func_name = f["FunctionName"]
                runtime = f.get("Runtime", "unknown")
                memory = f.get("MemorySize", 128)
                timeout = f.get("Timeout", 3.0)  # Ingest timeout config
                created_dt_str = f.get("LastModified", "")
                
                # Parse Lambda modified date (e.g. 2026-07-12T12:00:00.000+0000)
                created_dt = None
                if created_dt_str:
                    try:
                        created_dt = datetime.strptime(created_dt_str.split(".")[0], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                    except Exception:
                        created_dt = base_time
                
                # Retrieve tags
                tags_dict = {}
                try:
                    t_resp = lambda_client.list_tags(Resource=f["FunctionArn"])
                    tags_dict = t_resp.get("Tags", {})
                except Exception:
                    pass

                # Normalize Environment tag
                env_val = None
                for k, v in list(tags_dict.items()):
                    if k.lower() in ("environment", "env"):
                        env_val = v
                        break
                
                if env_val:
                    tags_dict["Environment"] = env_val.capitalize() if env_val.lower() in ("development", "production", "staging") else env_val
                else:
                    name_lower = func_name.lower()
                    if "prod" in name_lower:
                        tags_dict["Environment"] = "Production"
                    else:
                        tags_dict["Environment"] = "Development"

                region = settings.AWS_DEFAULT_REGION
                state = "active"
                
                resource = self.db.query(CloudResource).filter(CloudResource.resource_id == func_name).first()
                if not resource:
                    resource = CloudResource(
                        resource_id=func_name,
                        resource_type="lambda",
                        resource_name=func_name,
                        state=state,
                        region=region,
                        launch_time=created_dt,
                        tags=tags_dict,
                        service_metadata={"runtime": runtime, "memory_size": memory, "timeout": timeout}
                    )
                    self.db.add(resource)
                else:
                    resource.state = state
                    resource.region = region
                    resource.launch_time = created_dt
                    resource.tags = tags_dict
                    resource.service_metadata = {"runtime": runtime, "memory_size": memory, "timeout": timeout}
                
                self.db.commit()
                synced_functions += 1
                
                # Ingest Invocations, Errors, and Duration metrics from CloudWatch
                invocations_dp = _get_cw_metric(cw_client, "AWS/Lambda", "Invocations", "FunctionName", func_name, start_time, base_time, statistic="Sum")
                errors_dp = _get_cw_metric(cw_client, "AWS/Lambda", "Errors", "FunctionName", func_name, start_time, base_time, statistic="Sum")
                duration_dp = _get_cw_metric(cw_client, "AWS/Lambda", "Duration", "FunctionName", func_name, start_time, base_time, statistic="Average")
                
                # Map metrics by timestamp normalized to UTC hourly bucket
                def _to_utc_hour(dt):
                    if dt.tzinfo is not None:
                        return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
                    return dt.replace(tzinfo=timezone.utc, minute=0, second=0, microsecond=0)

                inv_map = {_to_utc_hour(dp["Timestamp"]): dp.get("Sum", dp.get("Average", 0.0)) for dp in invocations_dp}
                err_map = {_to_utc_hour(dp["Timestamp"]): dp.get("Sum", dp.get("Average", 0.0)) for dp in errors_dp}
                dur_map = {_to_utc_hour(dp["Timestamp"]): dp.get("Average", 0.0) for dp in duration_dp}
                
                latest_dur = duration_dp[-1].get("Average", 0.0) if duration_dp else 0.0

                # Reset existing 24h telemetry values to 0.0 before writing live CloudWatch datapoints
                self.db.query(TelemetryMetric).filter(
                    TelemetryMetric.resource_id == func_name,
                    TelemetryMetric.timestamp >= start_time
                ).update({"metric_value": 0.0}, synchronize_session=False)

                for h in range(24, 0, -1):
                    ts = (base_time - timedelta(hours=h)).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
                    inv_val = inv_map.get(ts, 0.0)
                    err_val = err_map.get(ts, 0.0)
                    dur_val = dur_map.get(ts, latest_dur if inv_val > 0 else 0.0)

                    self._upsert_metric(func_name, "lambda", "Invocations", float(inv_val), ts, auto_commit=False)
                    self._upsert_metric(func_name, "lambda", "Errors", float(err_val), ts, auto_commit=False)
                    self._upsert_metric(func_name, "lambda", "Duration", float(dur_val), ts, auto_commit=False)
                    synced_metrics += 3

                # Compute accurate 24h totals from live CloudWatch
                total_inv_24h = sum(inv_map.values())
                valid_durations = [v for v in dur_map.values() if v > 0]
                avg_dur_24h = (sum(valid_durations) / len(valid_durations)) if valid_durations else latest_dur

                resource.service_metadata = {
                    "runtime": runtime,
                    "memory_size": memory,
                    "timeout": timeout,
                    "invocations_24h": round(total_inv_24h, 0),
                    "avg_duration_ms": round(avg_dur_24h, 2)
                }
                self.db.commit()
                    
            log_system_event(
                self.db, 
                "COLLECTOR", 
                "SUCCESS", 
                f"AWS Ingestion Service (Lambda Live): Synced {synced_functions} functions, {synced_metrics} metrics across 24h timeline."
            )
            return {"status": "success", "mode": "live", "instances_synced": synced_functions, "metrics_synced": synced_metrics}
        except Exception as e:
            log_system_event(self.db, "COLLECTOR", "ERROR", f"Lambda Ingestion Service failed: {str(e)}")
            return {"status": "error", "mode": "live", "instances_synced": 0, "metrics_synced": 0, "error": str(e)}

def _get_cw_metric(cw_client, namespace: str, metric_name: str, dimension_name: str, dimension_value: str, start_time: datetime, end_time: datetime, period: int = 3600, extra_dimensions: list = None, statistic: str = "Average") -> list:
    try:
        dimensions = [{"Name": dimension_name, "Value": dimension_value}]
        if extra_dimensions:
            dimensions.extend(extra_dimensions)
        response = cw_client.get_metric_statistics(
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dimensions,
            StartTime=start_time,
            EndTime=end_time,
            Period=period,
            Statistics=[statistic]
        )
        datapoints = response.get("Datapoints", [])
        print(f"[CloudWatch Ingestion] Namespace: {namespace} | Metric: {metric_name} | Resource: {dimension_value} | Datapoints Received: {len(datapoints)}")
        if datapoints:
            print(f"   -> Sample Datapoint ({statistic}): {datapoints[0]}")
        return datapoints
    except Exception as e:
        print(f"[CloudWatch Ingestion ERROR] Failed to fetch {metric_name} for {dimension_value}: {str(e)}")
        return []

# Register the collectors to ServiceRegistry
ServiceRegistry.register_collector("ec2", EC2Collector)
ServiceRegistry.register_collector("s3", S3Collector)
ServiceRegistry.register_collector("lambda", LambdaCollector)
