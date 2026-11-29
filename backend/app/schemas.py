from pydantic import BaseModel, model_validator
from datetime import datetime
from typing import Optional
import json

class EC2InstanceBase(BaseModel):
    instance_id: str
    instance_type: str
    state: str
    region: str
    launch_time: Optional[datetime] = None
    tags: Optional[dict] = None

class EC2InstanceCreate(EC2InstanceBase):
    pass

class EC2InstanceResponse(EC2InstanceBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class TelemetryMetricBase(BaseModel):
    instance_id: str
    timestamp: datetime
    cpu_utilization: Optional[float] = None
    memory_utilization: Optional[float] = None
    network_in: Optional[float] = None
    network_out: Optional[float] = None
    bucket_size_bytes: Optional[float] = None
    number_of_objects: Optional[float] = None
    invocations: Optional[float] = None
    errors: Optional[float] = None
    duration: Optional[float] = None

class TelemetryMetricCreate(TelemetryMetricBase):
    pass

class TelemetryMetricResponse(TelemetryMetricBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class ProcessedMetricBase(BaseModel):
    instance_id: str
    raw_metric_id: int
    timestamp: datetime
    cpu_utilization: float
    cpu_normalized: float
    rolling_average_cpu: float
    network_total_mb: float
    cpu_load_category: str
    is_idle: bool

class ProcessedMetricCreate(ProcessedMetricBase):
    pass

class ProcessedMetricResponse(ProcessedMetricBase):
    id: int
    created_at: datetime
    
    # Service-specific fields (optional)
    bucket_size_bytes: Optional[float] = None
    number_of_objects: Optional[int] = None
    invocations: Optional[int] = None
    errors: Optional[int] = None
    duration: Optional[float] = None

    class Config:
        from_attributes = True

class OptimizationCandidateBase(BaseModel):
    instance_id: str
    rule_name: str
    severity: str
    metrics_summary: dict
    finding_reason: str
    is_active: bool

class OptimizationCandidateCreate(OptimizationCandidateBase):
    pass

class OptimizationCandidateResponse(OptimizationCandidateBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class CloudResourceBase(BaseModel):
    resource_id: str
    resource_type: str
    resource_name: Optional[str] = None
    state: str
    region: str
    launch_time: Optional[datetime] = None
    tags: Optional[dict] = None
    service_metadata: Optional[dict] = None

class CloudResourceCreate(CloudResourceBase):
    pass

class CloudResourceResponse(CloudResourceBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class OptimizationDecisionBase(BaseModel):
    instance_id: str
    candidate_id: Optional[int] = None
    decision: str
    rank_priority: int
    
    # Sprint 10 Fields
    rank_order: int = 1
    is_primary: bool = True
    is_policy_compliant: bool = True
    decision_score: Optional[float] = None
    decision_strategy_version: str = "v1.0.0"
    scoring_details: Optional[dict] = None
    
    estimated_monthly_savings: float
    rationale: str
    confidence_score: float = 1.0  # Added
    risk_level: str = "Low"  # Added
    is_active: bool
    compliance_status: Optional[str] = "Approved"
    operator_status: Optional[str] = "Approved"
    
    # Automated Optimization Lifecycle
    execution_stage: Optional[str] = "ANALYZED"
    execution_due_at: Optional[datetime] = None
    cooldown_until: Optional[datetime] = None
    cancellation_reason: Optional[str] = None

class OptimizationDecisionCreate(OptimizationDecisionBase):
    pass

class OptimizationDecisionResponse(OptimizationDecisionBase):
    id: int
    created_at: datetime
    telemetry_used: Optional[str] = None
    current_configuration: Optional[str] = None
    recommended_configuration: Optional[str] = None
    reason: Optional[str] = None
    factor_contribution: Optional[str] = None

    class Config:
        from_attributes = True

    @model_validator(mode='before')
    @classmethod
    def parse_structured_rationale(cls, data):
        rationale_str = getattr(data, "rationale", None)
        if rationale_str is None and isinstance(data, dict):
            rationale_str = data.get("rationale")
            
        if rationale_str and isinstance(rationale_str, str) and rationale_str.startswith("{"):
            try:
                parsed = json.loads(rationale_str)
                res_dict = {
                    "id": getattr(data, "id", None) if not isinstance(data, dict) else data.get("id"),
                    "instance_id": getattr(data, "instance_id", None) if not isinstance(data, dict) else data.get("instance_id"),
                    "candidate_id": getattr(data, "candidate_id", None) if not isinstance(data, dict) else data.get("candidate_id"),
                    "decision": getattr(data, "decision", None) if not isinstance(data, dict) else data.get("decision"),
                    "rank_priority": getattr(data, "rank_priority", None) if not isinstance(data, dict) else data.get("rank_priority"),
                    "rank_order": getattr(data, "rank_order", 1) if not isinstance(data, dict) else data.get("rank_order", 1),
                    "is_primary": getattr(data, "is_primary", True) if not isinstance(data, dict) else data.get("is_primary", True),
                    "is_policy_compliant": getattr(data, "is_policy_compliant", True) if not isinstance(data, dict) else data.get("is_policy_compliant", True),
                    "decision_score": getattr(data, "decision_score", None) if not isinstance(data, dict) else data.get("decision_score"),
                    "decision_strategy_version": getattr(data, "decision_strategy_version", "v1.0.0") if not isinstance(data, dict) else data.get("decision_strategy_version", "v1.0.0"),
                    "scoring_details": getattr(data, "scoring_details", None) if not isinstance(data, dict) else data.get("scoring_details"),
                    "estimated_monthly_savings": getattr(data, "estimated_monthly_savings", None) if not isinstance(data, dict) else data.get("estimated_monthly_savings"),
                    "rationale": parsed.get("reason", ""),
                    "confidence_score": getattr(data, "confidence_score", 1.0) if not isinstance(data, dict) else data.get("confidence_score"),
                    "risk_level": getattr(data, "risk_level", "Low") if not isinstance(data, dict) else data.get("risk_level"),
                    "is_active": getattr(data, "is_active", True) if not isinstance(data, dict) else data.get("is_active"),
                    "created_at": getattr(data, "created_at", None) if not isinstance(data, dict) else data.get("created_at"),
                    "telemetry_used": parsed.get("telemetry_used"),
                    "current_configuration": parsed.get("current_configuration"),
                    "recommended_configuration": parsed.get("recommended_configuration"),
                    "reason": parsed.get("reason"),
                    "factor_contribution": parsed.get("factor_contribution")
                }
                return res_dict
            except Exception:
                pass
        return data

class PolicyResponse(BaseModel):
    id: int
    name: str
    description: str
    is_enabled: bool

    class Config:
        from_attributes = True

class NestedDecisionSummary(BaseModel):
    instance_id: str
    decision: str
    estimated_monthly_savings: float
    risk_level: str
    confidence_score: float
    telemetry_used: Optional[str] = None
    current_configuration: Optional[str] = None
    recommended_configuration: Optional[str] = None
    reason: Optional[str] = None
    factor_contribution: Optional[str] = None

    class Config:
        from_attributes = True

class PolicyEvaluationResponse(BaseModel):
    id: int
    decision_id: int
    policy_id: Optional[int] = None
    status: str
    compliance_status: str
    reason: str
    reviewed_by: str
    operator_status: str
    updated_at: datetime
    created_at: datetime
    decision_details: Optional[NestedDecisionSummary] = None

    class Config:
        from_attributes = True

class AutomationAuditLogResponse(BaseModel):
    id: int
    instance_id: str
    action: str
    status: str
    execution_type: str
    operator: str
    details: str
    created_at: datetime

    class Config:
        from_attributes = True

class SystemEventResponse(BaseModel):
    id: int
    timestamp: datetime
    engine: str
    status: str
    message: str

    class Config:
        from_attributes = True


class RecommendationFeedbackResponse(BaseModel):
    id: int
    decision_id: int
    resource_id: str
    resource_type: str
    model_version: str
    dataset_version: str
    prediction_timestamp: datetime
    ml_applied: bool
    fallback_reason: Optional[str] = None
    features: dict
    predictions: dict
    outcome: str
    reason_code: Optional[str] = None
    reason_details: Optional[str] = None
    predicted_savings: float
    realized_savings: float
    attribution_method: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ModelPerformanceMonitoringResponse(BaseModel):
    decision_count: int
    fallback_count: int
    fallback_rate_percent: float
    acceptance_rate_percent: float
    rejection_rate_percent: float
    execution_rate_percent: float
    average_confidence_percent: float
    total_predicted_savings: float
    total_realized_savings: float
    realized_savings_ratio: float
    rejection_reasons_breakdown: dict[str, int]


class FeatureDriftDetail(BaseModel):
    feature_name: str
    psi_score: float
    drift_status: str  # "Stable", "Moderate Drift", "Significant Drift"
    warning_flag: bool


class PredictionDriftDetail(BaseModel):
    target_name: str
    psi_score: float
    drift_status: str  # "Stable", "Moderate Drift", "Significant Drift"
    warning_flag: bool


class DriftReportResponse(BaseModel):
    service_type: str
    status: str  # "Success", "Insufficient Samples"
    sample_count: int
    min_samples_required: int
    feature_drift: list[FeatureDriftDetail]
    prediction_drift: list[PredictionDriftDetail]


class ModelLineageItem(BaseModel):
    service_type: str
    model_version: str
    train_timestamp: Optional[str] = None
    training_dataset_version: str
    feedback_dataset_version: str


class ModelLineageResponse(BaseModel):
    lineage_records: list[ModelLineageItem]


class FeedbackOverrideRequest(BaseModel):
    reason_code: str
    reason_details: Optional[str] = None


class AssessmentSnapshotDTO(BaseModel):
    features_snapshot: dict
    shap_summary: dict
    model_version: str
    prediction_confidence: float
    prediction_metadata: dict


class ExplanationSnapshotResponse(BaseModel):
    id: int
    decision_id: int
    resource_id: str
    resource_type: str
    recommendation_reasoning: str
    decision_score: Optional[float] = None
    decision_score_breakdown: dict
    expected_savings: float
    business_impact: dict
    decision_confidence: float
    model_version: str
    decision_strategy_version: str
    explanation_schema_version: str
    features_snapshot: dict
    shap_summary: dict
    alternative_rankings: list
    created_at: datetime

    class Config:
        from_attributes = True


class AuthorizedUserBase(BaseModel):
    email: str
    role: str
    status: str
    uid: Optional[str] = None
    is_aws_authorized: bool = False
    active_workspace_id: Optional[str] = None


class AuthorizedUserResponse(AuthorizedUserBase):
    class Config:
        from_attributes = True


class WorkspaceResponse(BaseModel):
    id: str
    owner_uid: str
    workspace_name: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class BootstrapResponse(BaseModel):
    workspace_id: str
    uid: str
    email: str
    is_aws_authorized: bool


class AdminEnrollRequest(BaseModel):
    approval_secret: str


class AdminEnrollResponse(BaseModel):
    workspace_id: str
    uid: str
    email: str
    is_aws_authorized: bool
    status: str


class AnalyticsReasoningDTO(BaseModel):
    overall_assessment: str
    summary: str
    observation_status: str
    is_provisional: bool
    idle_analysis: str
    trend_analysis: str
    risk_analysis: str
    cost_analysis: str


class CpuForecastItem(BaseModel):
    timestamp: datetime
    cpu_predicted: float


class PredictionItemResponse(BaseModel):
    instance_id: str
    instance_type: str
    state: str
    idle_probability: float
    hourly_rate: float
    base_monthly_cost: float
    predicted_monthly_cost: float
    active_ratio: float
    cpu_forecast: list[CpuForecastItem]
    reasoning: AnalyticsReasoningDTO


class SystemAnalyticsReasoningDTO(BaseModel):
    overall_assessment: str
    summary: str
    utilization_overview: str
    anomaly_overview: str


class SystemAnalyticsSummary(BaseModel):
    total_instances: int
    running_instances: int
    stopped_instances: int
    total_anomalies_detected: int


class SystemAnalyticsResponse(BaseModel):
    summary: SystemAnalyticsSummary
    load_distribution: dict[str, int]
    anomalies: list[dict]
    system_reasoning: SystemAnalyticsReasoningDTO






