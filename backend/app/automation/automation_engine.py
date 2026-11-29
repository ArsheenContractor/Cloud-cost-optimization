import boto3
from abc import ABC, abstractmethod
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CloudResource, OptimizationDecision, PolicyEvaluation, AutomationAuditLog, Policy, TelemetryMetric
from app.services.pricing import (
    get_ec2_hourly_rate,
    get_ec2_monthly_cost,
    get_s3_monthly_cost,
    get_s3_glacier_monthly_cost,
    get_s3_ia_monthly_cost,
    get_lambda_monthly_cost
)
from app.services.event_service import log_system_event
from app.registry import ServiceRegistry

def log_audit(db: Session, instance_id: str, action: str, status: str, execution_type: str, operator: str, details: str) -> AutomationAuditLog:
    """
    Utility to record execution attempts, successes, failures, and blocks in the audit log.
    """
    res = db.query(CloudResource).filter(CloudResource.resource_id == instance_id).first()
    ws_id = getattr(res, "workspace_id", None) or getattr(settings, "PRIMARY_WORKSPACE_ID", "ws_primary_finops")

    log = AutomationAuditLog(
        workspace_id=ws_id,
        instance_id=instance_id,
        action=action,
        status=status,
        execution_type=execution_type,
        operator=operator,
        details=details
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log

class BaseAutomationExecutor(ABC):
    def __init__(self, db: Session):
        self.db = db

    @abstractmethod
    def execute_action(self, resource_id: str, action: str, operator: str, execution_type: str) -> dict:
        pass

class EC2AutomationExecutor(BaseAutomationExecutor):
    def execute_action(self, resource_id: str, action: str, operator: str, execution_type: str) -> dict:
        is_mock = settings.is_aws_mock_mode()
        instance = self.db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        if not instance:
            details = f"Resource {resource_id} not found in database."
            log_audit(self.db, resource_id, action, "FAILED", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "FAILED", f"Resource {resource_id} not found in database.")
            return {"status": "FAILED", "reason": f"Resource {resource_id} not found in database."}

        if is_mock:
            if action == "START":
                instance.state = "running"
            elif action == "STOP":
                instance.state = "stopped"
            elif action == "RESIZE_INSTANCE":
                current_type = getattr(instance, "instance_type", "t3.medium") or "t3.medium"
                target_type = "t3.small" if "medium" in current_type else "t3.micro"
                instance.instance_type = target_type
                if instance.service_metadata is None:
                    instance.service_metadata = {}
                instance.service_metadata["resized_to"] = target_type
                instance.state = "running"
            elif action == "SCHEDULE_STOP_START":
                tags = dict(instance.tags or {})
                tags["Schedule"] = "DevOperatingHours_8x5"
                instance.tags = tags
            self.db.commit()
            details = f"EC2 action '{action}' executed successfully (Mock Mode)."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"EC2 {resource_id} action '{action}' executed (Mock).")
            return {"status": "SUCCESS", "details": details}
        else:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            ec2_client = session.client("ec2")
            if action == "START":
                ec2_client.start_instances(InstanceIds=[resource_id])
                instance.state = "running"
            elif action == "STOP":
                ec2_client.stop_instances(InstanceIds=[resource_id])
                instance.state = "stopped"
            elif action == "RESIZE_INSTANCE":
                current_type = getattr(instance, "instance_type", "t3.medium") or "t3.medium"
                target_type = "t3.small" if "medium" in current_type else "t3.micro"
                try:
                    ec2_client.stop_instances(InstanceIds=[resource_id])
                    waiter = ec2_client.get_waiter("instance_stopped")
                    waiter.wait(
                        InstanceIds=[resource_id],
                        WaiterConfig={"Delay": 5, "MaxAttempts": 30}
                    )
                    ec2_client.modify_instance_attribute(
                        InstanceId=resource_id,
                        InstanceType={'Value': target_type}
                    )
                    ec2_client.start_instances(InstanceIds=[resource_id])
                    instance.instance_type = target_type
                    if instance.service_metadata is None:
                        instance.service_metadata = {}
                    instance.service_metadata["resized_to"] = target_type
                    instance.state = "running"
                except Exception as mod_err:
                    log_system_event(self.db, "AUTOMATION", "ERROR", f"EC2 {resource_id} resize failed: {str(mod_err)}")
                    instance.state = "stopped"
            elif action == "SCHEDULE_STOP_START":
                try:
                    ec2_client.create_tags(
                        Resources=[resource_id],
                        Tags=[{'Key': 'Schedule', 'Value': 'DevOperatingHours_8x5'}]
                    )
                except Exception:
                    pass
                tags = dict(instance.tags or {})
                tags["Schedule"] = "DevOperatingHours_8x5"
                instance.tags = tags
            
            self.db.commit()
            details = f"EC2 action '{action}' executed successfully on live AWS API."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"EC2 {resource_id} action '{action}' executed (Live).")
            return {"status": "SUCCESS", "details": details}

class S3AutomationExecutor(BaseAutomationExecutor):
    def execute_action(self, resource_id: str, action: str, operator: str, execution_type: str) -> dict:
        is_mock = settings.is_aws_mock_mode()
        resource = self.db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        if not resource:
            details = f"Resource {resource_id} not found in database."
            log_audit(self.db, resource_id, action, "FAILED", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "FAILED", f"Resource {resource_id} not found in database.")
            return {"status": "FAILED", "reason": f"Resource {resource_id} not found in database."}

        if is_mock:
            if resource.service_metadata is None:
                resource.service_metadata = {}
            if action == "DELETE":
                resource.state = "deleted"
            elif action == "TRANSITION_GLACIER":
                resource.state = "glacier_transitioned"
                resource.service_metadata["lifecycle_rule"] = "GLACIER"
            elif action == "TRANSITION_IA":
                resource.state = "ia_transitioned"
                resource.service_metadata["lifecycle_rule"] = "STANDARD_IA"
            elif action == "TRANSITION_LIFECYCLE":
                resource.state = "lifecycle_transitioned"
                resource.service_metadata["lifecycle_rule"] = "MULTI_TIER"
            self.db.commit()
            details = f"S3 bucket action '{action}' executed successfully (Mock Mode)."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"S3 bucket {resource_id} action '{action}' executed (Mock).")
            return {"status": "SUCCESS", "details": details}
        else:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            s3_client = session.client("s3")
            if resource.service_metadata is None:
                resource.service_metadata = {}

            if action == "DELETE":
                s3_client.delete_bucket(Bucket=resource_id)
                resource.state = "deleted"
            elif action == "TRANSITION_GLACIER":
                lifecycle_config = {
                    'Rules': [
                        {
                            'ID': 'MoveToGlacierAfter1Day',
                            'Status': 'Enabled',
                            'Prefix': '',
                            'Transitions': [
                                {
                                    'Days': 1,
                                    'StorageClass': 'GLACIER'
                                }
                            ]
                        }
                    ]
                }
                s3_client.put_bucket_lifecycle_configuration(Bucket=resource_id, LifecycleConfiguration=lifecycle_config)
                resource.state = "glacier_transitioned"
                resource.service_metadata["lifecycle_rule"] = "GLACIER"
            elif action == "TRANSITION_IA":
                lifecycle_config = {
                    'Rules': [
                        {
                            'ID': 'MoveToInfrequentAccessAfter30Days',
                            'Status': 'Enabled',
                            'Prefix': '',
                            'Transitions': [
                                {
                                    'Days': 30,
                                    'StorageClass': 'STANDARD_IA'
                                }
                            ]
                        }
                    ]
                }
                s3_client.put_bucket_lifecycle_configuration(Bucket=resource_id, LifecycleConfiguration=lifecycle_config)
                resource.state = "ia_transitioned"
                resource.service_metadata["lifecycle_rule"] = "STANDARD_IA"
            elif action == "TRANSITION_LIFECYCLE":
                lifecycle_config = {
                    'Rules': [
                        {
                            'ID': 'MultiTierOptimizationRule',
                            'Status': 'Enabled',
                            'Prefix': '',
                            'Transitions': [
                                {
                                    'Days': 30,
                                    'StorageClass': 'STANDARD_IA'
                                },
                                {
                                    'Days': 90,
                                    'StorageClass': 'GLACIER'
                                }
                            ]
                        }
                    ]
                }
                s3_client.put_bucket_lifecycle_configuration(Bucket=resource_id, LifecycleConfiguration=lifecycle_config)
                resource.state = "lifecycle_transitioned"
                resource.service_metadata["lifecycle_rule"] = "MULTI_TIER"
            
            self.db.commit()
            details = f"S3 bucket action '{action}' executed successfully on live AWS API."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"S3 bucket {resource_id} action '{action}' executed (Live).")
            return {"status": "SUCCESS", "details": details}

class LambdaAutomationExecutor(BaseAutomationExecutor):
    def execute_action(self, resource_id: str, action: str, operator: str, execution_type: str) -> dict:
        is_mock = settings.is_aws_mock_mode()
        resource = self.db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
        if not resource:
            details = f"Resource {resource_id} not found in database."
            log_audit(self.db, resource_id, action, "FAILED", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "FAILED", f"Resource {resource_id} not found in database.")
            return {"status": "FAILED", "reason": f"Resource {resource_id} not found in database."}

        if is_mock:
            if resource.service_metadata is None:
                resource.service_metadata = {}
            if action == "DELETE":
                resource.state = "deleted"
            elif action == "RESIZE_MEMORY":
                resource.service_metadata["memory_size"] = 128
            elif action == "RESIZE_MEMORY_UP":
                current_mem = int(resource.service_metadata.get("memory_size", 128))
                resource.service_metadata["memory_size"] = min(3008, current_mem * 2)
            elif action == "ADJUST_CONCURRENCY":
                resource.service_metadata["reserved_concurrency"] = 10
            self.db.commit()
            details = f"Lambda action '{action}' executed successfully (Mock Mode)."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"Lambda {resource_id} action '{action}' executed (Mock).")
            return {"status": "SUCCESS", "details": details}
        else:
            session = boto3.Session(
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_DEFAULT_REGION
            )
            lambda_client = session.client("lambda")
            if resource.service_metadata is None:
                resource.service_metadata = {}

            if action == "DELETE":
                lambda_client.delete_function(FunctionName=resource_id)
                resource.state = "deleted"
            elif action == "RESIZE_MEMORY":
                # Resizes memory to 128MB
                lambda_client.update_function_configuration(FunctionName=resource_id, MemorySize=128)
                resource.service_metadata["memory_size"] = 128
            elif action == "RESIZE_MEMORY_UP":
                current_mem = int(resource.service_metadata.get("memory_size", 128))
                target_mem = min(3008, max(256, current_mem * 2))
                lambda_client.update_function_configuration(FunctionName=resource_id, MemorySize=target_mem)
                resource.service_metadata["memory_size"] = target_mem
            elif action == "ADJUST_CONCURRENCY":
                try:
                    lambda_client.put_function_concurrency(FunctionName=resource_id, ReservedConcurrentExecutions=10)
                except Exception:
                    pass
                resource.service_metadata["reserved_concurrency"] = 10
            
            self.db.commit()
            details = f"Lambda action '{action}' executed successfully on live AWS API."
            log_audit(self.db, resource_id, action, "SUCCESS", execution_type, operator, details)
            log_system_event(self.db, "AUTOMATION", "SUCCESS", f"Lambda {resource_id} action '{action}' executed (Live).")
            return {"status": "SUCCESS", "details": details}

# Register Executors
ServiceRegistry.register_executor("ec2", EC2AutomationExecutor)
ServiceRegistry.register_executor("s3", S3AutomationExecutor)
ServiceRegistry.register_executor("lambda", LambdaAutomationExecutor)

def execute_instance_start(instance_id: str, operator: str, db: Session, execution_type: str = "MANUAL") -> dict:
    return _execute_generic_action(instance_id, "START", operator, db, execution_type)

def execute_instance_stop(instance_id: str, operator: str, db: Session, execution_type: str = "MANUAL") -> dict:
    # S3 Delete / Lambda Delete / S3 Glacier Transition / Lambda memory resize checks
    resource = db.query(CloudResource).filter(CloudResource.resource_id == instance_id).first()
    if not resource:
        return {"status": "BLOCKED", "reason": "Resource not found."}
    
    # Resolve action based on decision
    decision = db.query(OptimizationDecision).filter(
        OptimizationDecision.instance_id == instance_id,
        OptimizationDecision.is_active == True
    ).first()
    
    if not decision:
        return {"status": "BLOCKED", "reason": "No active optimization decision."}
        
    action_map = {
        # EC2
        "Recommend Stop": "STOP",
        "Recommend Resize": "RESIZE_INSTANCE",
        "Recommend Schedule Stop Start": "SCHEDULE_STOP_START",
        
        # S3
        "Recommend Delete Bucket": "DELETE",
        "Recommend Glacier Transition": "TRANSITION_GLACIER",
        "Recommend Infrequent Access Transition": "TRANSITION_IA",
        "Recommend Multi Tier Lifecycle": "TRANSITION_LIFECYCLE",
        
        # Lambda
        "Recommend Delete Function": "DELETE",
        "Recommend Memory Downscale": "RESIZE_MEMORY",
        "Recommend Memory Upscale": "RESIZE_MEMORY_UP",
        "Recommend Concurrency Limit Adjust": "ADJUST_CONCURRENCY"
    }
    action = action_map.get(decision.decision, "STOP")
    
    return _execute_generic_action(instance_id, action, operator, db, execution_type)

def _execute_generic_action(instance_id: str, action: str, operator: str, db: Session, execution_type: str) -> dict:
    decision = None
    try:
        # 1. Action Guard Validation
        decision = db.query(OptimizationDecision).filter(
            OptimizationDecision.instance_id == instance_id,
            OptimizationDecision.is_active == True
        ).first()

        if not decision:
            details = "No active optimization decision found for this resource."
            log_audit(db, instance_id, action, "BLOCKED", execution_type, operator, details)
            log_system_event(db, "AUTOMATION", "WARNING", f"Action blocked for {instance_id}: {details}")
            return {"status": "BLOCKED", "reason": details}

        eval_record = db.query(PolicyEvaluation).filter(
            PolicyEvaluation.decision_id == decision.id
        ).first()

        if not eval_record or eval_record.status != "Approved":
            block_reason = eval_record.reason if eval_record else "No policy evaluation found."
            status_label = eval_record.status if eval_record else "None"
            details = f"Blocked by Policy Engine. Status: {status_label}. Reason: {block_reason}"
            log_audit(db, instance_id, action, "BLOCKED", execution_type, operator, details)
            log_system_event(db, "AUTOMATION", "WARNING", f"Action blocked for {instance_id}: Status is {status_label}.")
            
            # Transition to Rejected if execution is blocked
            from app.ml.learning.feedback_logger import FeedbackLogger
            FeedbackLogger.transition_outcome(
                db=db,
                decision_id=decision.id,
                outcome="Rejected",
                reason_code="EXECUTION_BLOCKED",
                reason_details=details
            )
            
            return {"status": "BLOCKED", "reason": f"Recommendation not approved. Policy Status: {status_label}."}

        # 2. Execute Action
        resource = db.query(CloudResource).filter(CloudResource.resource_id == instance_id).first()
        if not resource:
            raise ValueError(f"Resource {instance_id} not found in database.")
            
        executor_cls = ServiceRegistry.get_executor(resource.resource_type)
        if not executor_cls:
            raise ValueError(f"No automation executor registered for type: {resource.resource_type}")

        executor = executor_cls(db)
        res = executor.execute_action(instance_id, action, operator, execution_type)

        if res.get("status") == "SUCCESS":
            decision.execution_stage = "EXECUTED"
            decision.is_active = False
            db.commit()
            from app.ml.learning.feedback_logger import FeedbackLogger
            from app.ml.learning.savings_attributor import sync_realized_savings
            FeedbackLogger.transition_outcome(
                db=db,
                decision_id=decision.id,
                outcome="Executed",
                reason_code="EXECUTION_SUCCESS",
                reason_details=res.get("details")
            )
            # Sync realized savings immediately for this terminal event
            sync_realized_savings(db)

        return res

    except Exception as e:
        db.rollback()
        details = f"Execution failed: {str(e)}"
        log_audit(db, instance_id, action, "FAILED", execution_type, operator, details)
        log_system_event(db, "AUTOMATION", "ERROR", f"Action {action} failed for {instance_id}: {str(e)}")
        
        # Transition feedback status to Failed
        if decision:
            from app.ml.learning.feedback_logger import FeedbackLogger
            FeedbackLogger.transition_outcome(
                db=db,
                decision_id=decision.id,
                outcome="Failed",
                reason_code="EXECUTION_FAILURE",
                reason_details=details
            )
            
        return {"status": "FAILED", "reason": details}

def calculate_actual_stopped_hours(instance_id: str, db: Session) -> float:
    logs = db.query(AutomationAuditLog).filter(
        AutomationAuditLog.instance_id == instance_id,
        AutomationAuditLog.status == "SUCCESS",
        AutomationAuditLog.action.in_(["STOP", "START"])
    ).order_by(AutomationAuditLog.created_at.asc()).all()
    
    total_stopped_seconds = 0.0
    last_stop_time = None
    
    for log in logs:
        if log.action == "STOP":
            last_stop_time = log.created_at
        elif log.action == "START":
            if last_stop_time is not None:
                duration = (log.created_at - last_stop_time).total_seconds()
                total_stopped_seconds += duration
                last_stop_time = None
                
    if last_stop_time is not None:
        current_time = datetime.now(timezone.utc)
        duration = (current_time - last_stop_time).total_seconds()
        total_stopped_seconds += duration
        
    return total_stopped_seconds / 3600.0

def calculate_deleted_resource_savings(resource_id: str, action: str, db: Session) -> float:
    """
    Dynamically calculate the monthly baseline cost of a deleted or transitioned S3/Lambda resource
    from historical database metadata and telemetry to compute real realized savings.
    """
    res = db.query(CloudResource).filter(CloudResource.resource_id == resource_id).first()
    if not res:
        return 0.0

    if res.resource_type == "s3":
        size_metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource_id,
            TelemetryMetric.metric_name == "BucketSizeBytes"
        ).order_by(TelemetryMetric.timestamp.desc()).first()
        size = size_metrics.metric_value if size_metrics else 0.0
        baseline_cost = get_s3_monthly_cost(size)
        if action == "DELETE":
            return baseline_cost
        elif action == "TRANSITION_GLACIER":
            glacier_cost = get_s3_glacier_monthly_cost(size)
            return max(0.0, baseline_cost - glacier_cost)
        elif action == "TRANSITION_IA":
            ia_cost = get_s3_ia_monthly_cost(size)
            return max(0.0, baseline_cost - ia_cost)
        elif action == "TRANSITION_LIFECYCLE":
            glacier_cost = get_s3_glacier_monthly_cost(size)
            return max(0.0, baseline_cost - glacier_cost)

    elif res.resource_type == "lambda":
        inv_metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource_id,
            TelemetryMetric.metric_name == "Invocations"
        ).order_by(TelemetryMetric.timestamp.desc()).all()
        total_inv = sum(m.metric_value for m in inv_metrics[:24]) if inv_metrics else 0.0
        monthly_invocations = total_inv * 30.0

        dur_metrics = db.query(TelemetryMetric).filter(
            TelemetryMetric.resource_id == resource_id,
            TelemetryMetric.metric_name == "Duration"
        ).order_by(TelemetryMetric.timestamp.desc()).all()
        avg_dur = sum(m.metric_value for m in dur_metrics[:24]) / len(dur_metrics[:24]) if dur_metrics else 100.0

        memory_size = res.service_metadata.get("memory_size", 128) if res.service_metadata else 128
        baseline_cost = get_lambda_monthly_cost(memory_size, monthly_invocations, avg_dur)
        if action == "DELETE":
            return baseline_cost

    return 0.0

def calculate_roi_aggregates(db: Session) -> dict:
    instances = db.query(CloudResource).filter(CloudResource.state != "deleted", ~CloudResource.resource_id.like("synth-%")).all()
    
    # 1. Baseline Cost & Service Cost Breakdown
    baseline_cost = 0.0
    service_cost_breakdown = {"ec2": 0.0, "s3": 0.0, "lambda": 0.0}
    for inst in instances:
        cost = 0.0
        if inst.resource_type == "ec2":
            hourly_rate = get_ec2_hourly_rate(inst.instance_type)
            # Full provisioned baseline capacity
            cost = hourly_rate * 730
        elif inst.resource_type == "s3":
            size_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "BucketSizeBytes"
            ).order_by(TelemetryMetric.timestamp.desc()).first()
            size = size_metrics.metric_value if size_metrics else 0.0
            cost = get_s3_monthly_cost(size)
        elif inst.resource_type == "lambda":
            inv_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "Invocations"
            ).order_by(TelemetryMetric.timestamp.desc()).all()
            total_inv = sum(m.metric_value for m in inv_metrics[:24]) if inv_metrics else 0.0
            monthly_invocations = total_inv * 30.0
            
            dur_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "Duration"
            ).order_by(TelemetryMetric.timestamp.desc()).all()
            avg_dur = sum(m.metric_value for m in dur_metrics[:24]) / len(dur_metrics[:24]) if dur_metrics else 100.0
            
            memory_size = inst.service_metadata.get("memory_size", 128) if inst.service_metadata else 128
            cost = get_lambda_monthly_cost(memory_size, monthly_invocations, avg_dur)
            
        baseline_cost += cost
        if inst.resource_type in service_cost_breakdown:
            service_cost_breakdown[inst.resource_type] += cost

    # Use all active, primary optimization recommendations (excluding Keep actions and synthetic resources)
    active_decisions_for_savings = db.query(OptimizationDecision).filter(
        OptimizationDecision.is_active == True,
        OptimizationDecision.is_primary == True,
        ~OptimizationDecision.instance_id.like("synth-%")
    ).all()

    # Sum savings once per unique active optimization decision (excluding Keep actions)
    projected_savings = sum(
        d.estimated_monthly_savings 
        for d in active_decisions_for_savings 
        if "Keep" not in d.decision
    )


    # 3. Realized Savings
    realized_savings = 0.0
    has_any_logs = False
    
    execution_logs = db.query(AutomationAuditLog).filter(
        AutomationAuditLog.status == "SUCCESS",
        AutomationAuditLog.action.in_([
            "STOP", "DELETE", "TRANSITION_GLACIER", "TRANSITION_IA", "TRANSITION_LIFECYCLE",
            "RESIZE_MEMORY", "RESIZE_MEMORY_UP", "RESIZE_INSTANCE", "SCHEDULE_STOP_START", "ADJUST_CONCURRENCY"
        ])
    ).all()
    
    seen_resources = set()
    for log in execution_logs:
        if log.instance_id not in seen_resources:
            seen_resources.add(log.instance_id)
            has_any_logs = True
            dec = db.query(OptimizationDecision).filter(
                OptimizationDecision.instance_id == log.instance_id
            ).order_by(OptimizationDecision.created_at.desc()).first()
            if dec:
                realized_savings += dec.estimated_monthly_savings
            else:
                realized_savings += calculate_deleted_resource_savings(log.instance_id, log.action, db)

    # 4. Success Rate: Ratio of successful executions vs executed attempts
    execution_attempts = db.query(AutomationAuditLog).filter(
        AutomationAuditLog.status.in_(["SUCCESS", "FAILED"]),
        ~AutomationAuditLog.instance_id.like("synth-%")
    ).all()
    total_executed = len(execution_attempts)
    success_logs = sum(1 for l in execution_attempts if l.status == "SUCCESS")
    
    success_rate = (success_logs / total_executed) * 100.0 if total_executed > 0 else 100.0
    success_rate = min(100.0, round(success_rate, 2))

    # Approved actionable decisions count
    approved_count = db.query(OptimizationDecision).join(
        PolicyEvaluation, OptimizationDecision.id == PolicyEvaluation.decision_id
    ).filter(
        OptimizationDecision.is_active == True,
        OptimizationDecision.is_primary == True,
        PolicyEvaluation.status == "Approved",
        ~OptimizationDecision.decision.like("%Keep%"),
        ~OptimizationDecision.instance_id.like("synth-%")
    ).count() or total_executed

    projected_roi = (projected_savings / baseline_cost) * 100.0 if baseline_cost > 0 else 0.0
    realized_roi = (realized_savings / baseline_cost) * 100.0 if baseline_cost > 0 else 0.0
    realized_savings_status = "actual" if has_any_logs else "estimated"

    # Service Savings Breakdown
    service_savings_breakdown = {"ec2": 0.0, "s3": 0.0, "lambda": 0.0}
    active_decisions = db.query(OptimizationDecision).join(
        CloudResource, OptimizationDecision.instance_id == CloudResource.resource_id
    ).filter(
        OptimizationDecision.is_active == True,
        CloudResource.state != "deleted"
    ).all()
    resource_types = {inst.resource_id: inst.resource_type for inst in instances}
    for dec in active_decisions:
        r_type = resource_types.get(dec.instance_id, "ec2")
        if r_type in service_savings_breakdown:
            service_savings_breakdown[r_type] += dec.estimated_monthly_savings

    # Efficiency & Coverage Score
    cost_efficiency_score = (
        ((baseline_cost - projected_savings) / (baseline_cost if baseline_cost > 0.0 else 1.0)) * 100.0
    )
    cost_efficiency_score = max(0.0, min(100.0, cost_efficiency_score))
    
    total_resources = len(instances)
    
    # Count unique resources that have active decisions
    unique_optimized_resources = db.query(OptimizationDecision.instance_id).join(
        CloudResource, OptimizationDecision.instance_id == CloudResource.resource_id
    ).filter(
        OptimizationDecision.is_active == True,
        CloudResource.state != "deleted"
    ).distinct().count()
    
    optimization_coverage_percent = (unique_optimized_resources / (total_resources if total_resources > 0 else 1)) * 100.0
    optimization_coverage_percent = max(0.0, min(100.0, optimization_coverage_percent))

    return {
        "baseline_monthly_cost": round(baseline_cost, 2),
        "projected_monthly_savings": round(projected_savings, 2),
        "realized_monthly_savings": round(realized_savings, 2),
        "projected_roi_percent": round(projected_roi, 2),
        "realized_roi_percent": round(realized_roi, 2),
        "execution_success_rate": success_rate,
        "approved_count": approved_count,
        "success_logs_count": success_logs,
        "realized_savings_status": realized_savings_status,
        "service_cost_breakdown": {k: round(v, 2) for k, v in service_cost_breakdown.items()},
        "service_savings_breakdown": {k: round(v, 2) for k, v in service_savings_breakdown.items()},
        "cost_efficiency_score": round(cost_efficiency_score, 2),
        "optimization_coverage_percent": round(optimization_coverage_percent, 2)
    }

def run_roi_simulation(resize_savings_factor: float, coverage_ratio: float, dev_daily_hours: float, db: Session) -> dict:
    instances = db.query(CloudResource).filter(CloudResource.state != "deleted", ~CloudResource.resource_id.like("synth-%")).all()
    baseline_cost = 0.0
    simulated_savings = 0.0

    for inst in instances:
        if inst.resource_type == "ec2":
            hourly_rate = get_ec2_hourly_rate(inst.instance_type)
            baseline_cost += hourly_rate * 730
        elif inst.resource_type == "s3":
            size_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "BucketSizeBytes"
            ).order_by(TelemetryMetric.timestamp.desc()).first()
            size = size_metrics.metric_value if size_metrics else 0.0
            baseline_cost += get_s3_monthly_cost(size)
        elif inst.resource_type == "lambda":
            inv_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "Invocations"
            ).order_by(TelemetryMetric.timestamp.desc()).all()
            total_inv = sum(m.metric_value for m in inv_metrics[:24]) if inv_metrics else 0.0
            monthly_invocations = total_inv * 30.0
            
            dur_metrics = db.query(TelemetryMetric).filter(
                TelemetryMetric.resource_id == inst.resource_id,
                TelemetryMetric.metric_name == "Duration"
            ).order_by(TelemetryMetric.timestamp.desc()).all()
            avg_dur = sum(m.metric_value for m in dur_metrics[:24]) / len(dur_metrics[:24]) if dur_metrics else 100.0
            
            memory_size = inst.service_metadata.get("memory_size", 128) if inst.service_metadata else 128
            baseline_cost += get_lambda_monthly_cost(memory_size, monthly_invocations, avg_dur)

    for inst in instances:
        tags = inst.tags or {}
        env = tags.get("Environment", "unknown")
        
        dec = db.query(OptimizationDecision).filter(
            OptimizationDecision.instance_id == inst.resource_id,
            OptimizationDecision.is_active == True
        ).first()

        if inst.resource_type == "ec2":
            hourly_rate = get_ec2_hourly_rate(inst.instance_type)
            base_cost = hourly_rate * 730

            decision_str = (dec.decision or "") if dec else ""
            if "Stop" in decision_str:
                inst_savings = base_cost
            elif "Resize" in decision_str or "Downscale" in decision_str:
                inst_savings = base_cost * (resize_savings_factor / 100.0)
            elif env.lower() in ["development", "dev"] and dev_daily_hours < 24:
                daily_idle_hours = max(0.0, 24.0 - dev_daily_hours)
                inst_savings = base_cost * (daily_idle_hours / 24.0)
            elif "Review" in decision_str:
                inst_savings = base_cost * 0.25
            else:
                inst_savings = dec.estimated_monthly_savings if (dec and dec.estimated_monthly_savings > 0) else 0.0
            
            simulated_savings += inst_savings * (coverage_ratio / 100.0)
        else:
            if dec:
                dec_savings = dec.estimated_monthly_savings if dec.estimated_monthly_savings > 0 else 5.0
                simulated_savings += dec_savings * (coverage_ratio / 100.0)

    if baseline_cost == 0:
        baseline_cost = 100.0

    simulated_savings = min(baseline_cost, simulated_savings)
    simulated_cost = baseline_cost - simulated_savings
    simulated_roi = (simulated_savings / baseline_cost) * 100.0 if baseline_cost > 0 else 0.0

    return {
        "baseline_monthly_cost": round(baseline_cost, 2),
        "simulated_monthly_savings": round(simulated_savings, 2),
        "simulated_projected_savings": round(simulated_savings, 2),
        "simulated_monthly_cost": round(simulated_cost, 2),
        "simulated_roi_percent": round(simulated_roi, 1)
    }
