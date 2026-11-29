from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy.ext.hybrid import hybrid_property
from typing import Optional
from app.database import Base

class CloudResource(Base):
    __tablename__ = "cloud_resources"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    resource_id = Column(String, unique=True, index=True, nullable=False)
    resource_type = Column(String, index=True, nullable=False)  # "ec2", "s3", "lambda"
    resource_name = Column(String, nullable=True)
    state = Column(String, nullable=False)
    region = Column(String, nullable=False)
    launch_time = Column(DateTime, nullable=True)
    tags = Column(JSON, nullable=True)
    service_metadata = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @hybrid_property
    def instance_id(self):
        return self.resource_id

    @instance_id.setter
    def instance_id(self, value):
        self.resource_id = value

    @hybrid_property
    def instance_type(self):
        if self.service_metadata and "instance_type" in self.service_metadata:
            return self.service_metadata["instance_type"]
        return "unknown"

    @instance_type.setter
    def instance_type(self, value):
        if self.service_metadata is None:
            self.service_metadata = {}
        self.service_metadata["instance_type"] = value

# Backward compatibility alias
EC2Instance = CloudResource

class TelemetryMetric(Base):
    __tablename__ = "telemetry_metrics"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    resource_id = Column(String, ForeignKey("cloud_resources.resource_id"), index=True, nullable=False)
    resource_type = Column(String, index=True, nullable=False)  # "ec2", "s3", "lambda"
    metric_name = Column(String, index=True, nullable=False)  # e.g., "CPUUtilization", "BucketSizeBytes"
    metric_value = Column(Float, nullable=True)
    timestamp = Column(DateTime(timezone=True), index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @hybrid_property
    def instance_id(self):
        return self.resource_id

    @instance_id.setter
    def instance_id(self, value):
        self.resource_id = value

    @property
    def cpu_utilization(self) -> Optional[float]:
        if self.metric_name == "CPUUtilization":
            return self.metric_value
        return None

    @property
    def network_in(self) -> Optional[float]:
        if self.metric_name == "NetworkIn":
            return self.metric_value
        return None

    @property
    def network_out(self) -> Optional[float]:
        if self.metric_name == "NetworkOut":
            return self.metric_value
        return None

    @property
    def memory_utilization(self) -> Optional[float]:
        if self.metric_name == "MemoryUtilization":
            return self.metric_value
        return None

class ProcessedMetric(Base):
    __tablename__ = "processed_metrics"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    instance_id = Column(String, ForeignKey("cloud_resources.resource_id"), index=True, nullable=False)
    raw_metric_id = Column(Integer, ForeignKey("telemetry_metrics.id"), index=True, nullable=True)
    timestamp = Column(DateTime(timezone=True), index=True, nullable=False)
    cpu_utilization = Column(Float, nullable=False)
    cpu_normalized = Column(Float, nullable=False)
    rolling_average_cpu = Column(Float, nullable=False)
    network_total_mb = Column(Float, nullable=False)
    cpu_load_category = Column(String, nullable=False)
    is_idle = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @property
    def bucket_size_bytes(self) -> Optional[float]:
        if self.instance_id.startswith("s3-"):
            return self.network_total_mb * 1024.0 * 1024.0
        return None

    @property
    def number_of_objects(self) -> Optional[int]:
        if self.instance_id.startswith("s3-"):
            return int(self.cpu_utilization)
        return None

    @property
    def invocations(self) -> Optional[int]:
        if not self.instance_id.startswith("i-") and not self.instance_id.startswith("s3-"):
            return int(self.cpu_utilization)
        return None

    @property
    def duration(self) -> Optional[float]:
        if not self.instance_id.startswith("i-") and not self.instance_id.startswith("s3-"):
            return self.network_total_mb
        return None

    @property
    def errors(self) -> Optional[int]:
        return None

class OptimizationCandidate(Base):
    __tablename__ = "optimization_candidates"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    instance_id = Column(String, ForeignKey("cloud_resources.resource_id"), index=True, nullable=False)
    rule_name = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    metrics_summary = Column(JSON, nullable=False)
    finding_reason = Column(String, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class OptimizationDecision(Base):
    __tablename__ = "optimization_decisions"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    instance_id = Column(String, ForeignKey("cloud_resources.resource_id"), index=True, nullable=False)
    candidate_id = Column(Integer, ForeignKey("optimization_candidates.id"), nullable=True)
    decision = Column(String, nullable=False)  # "Recommend Stop", "Recommend Resize", etc.
    rank_priority = Column(Integer, nullable=False)  # 1 to 5
    
    # Sprint 10 additions
    rank_order = Column(Integer, default=1, nullable=False)
    is_primary = Column(Boolean, default=True, nullable=False)
    is_policy_compliant = Column(Boolean, default=True, nullable=False)
    decision_score = Column(Float, nullable=True)
    decision_strategy_version = Column(String, default="v1.0.0", nullable=False)
    scoring_details = Column(JSON, nullable=True)
    
    estimated_monthly_savings = Column(Float, nullable=False)
    rationale = Column(String, nullable=False)
    confidence_score = Column(Float, default=1.0, nullable=False)  # Added: confidence level
    risk_level = Column(String, default="Low", nullable=False)  # Added: operational risk level
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Automated Optimization Workflow Lifecycle (ANALYZED, SCHEDULED, EXECUTING, EXECUTED, CANCELLED, ABORTED_SPIKE)
    execution_stage = Column(String, default="ANALYZED", nullable=True)
    execution_due_at = Column(DateTime(timezone=True), nullable=True)
    cooldown_until = Column(DateTime(timezone=True), nullable=True)
    cancellation_reason = Column(String, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    @property
    def telemetry_used(self) -> str:
        return "Active CPU/Network telemetry"

    @property
    def current_configuration(self) -> str:
        if self.scoring_details and isinstance(self.scoring_details, dict):
            return self.scoring_details.get("current_configuration", "Standard")
        return "Standard"

    @property
    def recommended_configuration(self) -> str:
        if self.scoring_details and isinstance(self.scoring_details, dict):
            return self.scoring_details.get("recommended_configuration", "Optimized")
        return "Optimized"

    @property
    def reason(self) -> str:
        return self.rationale

    @property
    def factor_contribution(self) -> str:
        if self.scoring_details and isinstance(self.scoring_details, dict):
            factors = self.scoring_details.get("factors", {})
            return " | ".join(f"{k}: {v}" for k, v in factors.items())
        return ""

class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=False)
    is_enabled = Column(Boolean, default=True, nullable=False)

class PolicyEvaluation(Base):
    __tablename__ = "policy_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    decision_id = Column(Integer, ForeignKey("optimization_decisions.id"), index=True, nullable=False)
    policy_id = Column(Integer, ForeignKey("policies.id"), index=True, nullable=True)
    status = Column(String, nullable=False)  # "Approved", "Blocked", etc.
    reason = Column(String, nullable=False)
    reviewed_by = Column(String, default="System", nullable=False)
    operator_status = Column(String, default="Pending", nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    decision_details = relationship("OptimizationDecision")

class AutomationAuditLog(Base):
    __tablename__ = "automation_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    instance_id = Column(String, ForeignKey("cloud_resources.resource_id"), index=True, nullable=False)
    action = Column(String, nullable=False)  # e.g., "START", "STOP", "DELETE"
    status = Column(String, nullable=False)  # "SUCCESS", "FAILED", "BLOCKED"
    execution_type = Column(String, nullable=False)  # "AUTOMATED", "MANUAL"
    operator = Column(String, default="System", nullable=False)
    details = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class SystemEvent(Base):
    __tablename__ = "system_events"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    engine = Column(String, nullable=False)
    status = Column(String, nullable=False)
    message = Column(String, nullable=False)


class RecommendationFeedback(Base):
    __tablename__ = "recommendation_feedback"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    decision_id = Column(Integer, ForeignKey("optimization_decisions.id"), unique=True, index=True, nullable=False)
    resource_id = Column(String, nullable=False, index=True)
    resource_type = Column(String, nullable=False, index=True)  # "ec2", "s3", "lambda"

    # Model Lineage & Provenance
    model_version = Column(String, nullable=False)
    dataset_version = Column(String, nullable=False)
    prediction_timestamp = Column(DateTime(timezone=True), default=func.now(), nullable=False)

    # ML applied flag (for tracking fallback rates)
    ml_applied = Column(Boolean, default=True, nullable=False)
    fallback_reason = Column(String, nullable=True)

    # Inference State (Feature Vectors & Predictions ONLY - no raw telemetry)
    features = Column(JSON, nullable=False)      # Dict containing the finalized feature vector used for XGBoost
    predictions = Column(JSON, nullable=False)   # Dict containing predicted class, risk, potential, and confidence

    # Recommendation Lifecycle State
    outcome = Column(String, default="Generated", nullable=False)  # "Generated", "Accepted", "Rejected", "Executed", "Failed", "Expired"
    reason_code = Column(String, nullable=True)  # Predefined structured codes (e.g. POLICY_BLOCKED, FALSE_POSITIVE)
    reason_details = Column(String, nullable=True) # Optional human-readable notes (audit-only, excluded from analytics)

    # Savings Realization
    predicted_savings = Column(Float, nullable=False)
    realized_savings = Column(Float, default=0.0, nullable=False)
    attribution_method = Column(String, nullable=True)  # "EC2_STOPPED_HOURS", "S3_DELETION", "LAMBDA_RESIZE", etc.

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ExplanationSnapshot(Base):
    __tablename__ = "explanation_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(String, default="ws_primary_finops", nullable=False)
    decision_id = Column(Integer, ForeignKey("optimization_decisions.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    resource_id = Column(String, index=True, nullable=False)
    resource_type = Column(String, index=True, nullable=False)
    
    # Recommendation State
    recommendation_reasoning = Column(String, nullable=False)
    decision_score = Column(Float, nullable=True)
    decision_score_breakdown = Column(JSON, nullable=False)  # Weights and factor values
    
    # Context & Lineage
    expected_savings = Column(Float, nullable=False)
    business_impact = Column(JSON, nullable=False)           # Risk, environments, tags, criticality
    decision_confidence = Column(Float, nullable=False)
    
    # ML Prediction & SHAP (Immutable Snapshot - Primary Only)
    model_version = Column(String, nullable=False)
    decision_strategy_version = Column(String, nullable=False)
    explanation_schema_version = Column(String, default="v1.0.0", nullable=False)
    
    # Raw features and local SHAP values
    features_snapshot = Column(JSON, nullable=False)         # Features used in inference
    shap_summary = Column(JSON, nullable=False)              # Stored for primary recommendation only
    
    # Alternatives Context
    alternative_rankings = Column(JSON, nullable=False)      # List of [{decision, rank, score, breakdown, compliant, rationale}]
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(String(64), primary_key=True)
    owner_uid = Column(String(128), unique=True, nullable=False, index=True)
    workspace_name = Column(String(255), nullable=False, default="Personal Workspace")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class AuthorizedUser(Base):
    __tablename__ = "authorized_users"

    email = Column(String, primary_key=True, index=True, nullable=False)
    uid = Column(String(128), unique=True, index=True, nullable=True)
    role = Column(String, nullable=False, default="User")  # "Admin", "Engineer", "Viewer"
    status = Column(String, nullable=False, default="Active")  # "Active", "Inactive"
    is_aws_authorized = Column(Boolean, nullable=False, default=False)
    active_workspace_id = Column(String(64), ForeignKey("workspaces.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())







