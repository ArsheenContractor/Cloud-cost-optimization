from abc import ABC, abstractmethod
from sqlalchemy.orm import Session
import json
from typing import Optional

from app.models import CloudResource, OptimizationCandidate, OptimizationDecision
from app.services.pricing import (
    get_ec2_hourly_rate,
    get_ec2_monthly_cost,
    get_s3_monthly_cost,
    get_s3_glacier_monthly_cost,
    get_lambda_monthly_cost
)
from app.registry import ServiceRegistry
from app.assessment import ResourceAssessment
from app.config import settings

class BusinessContext:
    def __init__(
        self,
        environment: str,
        resource_tags: dict,
        estimated_savings: float,
        current_configuration: str,
        resource_criticality: str,
        service_type: str,
        organizational_constraints: dict
    ):
        self.environment = environment
        self.resource_tags = resource_tags
        self.estimated_savings = estimated_savings
        self.current_configuration = current_configuration
        self.resource_criticality = resource_criticality
        self.service_type = service_type
        self.organizational_constraints = organizational_constraints


class BaseRecommendationStrategy(ABC):
    def __init__(self, db: Session):
        self.db = db
        self.last_assessment = None

    def generate_recommendations(self, resource: CloudResource) -> dict:
        """
        Orchestrates Candidate retrieval, Assessment, and Business Context creation.
        Ensures strategies do not query telemetry database tables directly.
        """
        # 1. Retrieve active candidate
        candidate = self.db.query(OptimizationCandidate).filter(
            OptimizationCandidate.instance_id == resource.resource_id,
            OptimizationCandidate.is_active == True
        ).first()

        # 2. Invoke Assessment Engine (technical evaluation DTO)
        from app.assessment import AssessmentEngine
        assessment = AssessmentEngine.assess_resource(self.db, resource, candidate)
        self.last_assessment = assessment


        # 3. Calculate estimated savings and construct BusinessContext DTO
        tags = resource.tags or {}
        env = tags.get("Environment", "unknown")
        criticality = "Mission-Critical" if tags.get("Criticality") == "High" or env.lower() == "production" else "Standard"

        estimated_savings = 0.0
        current_config = "unknown"

        if resource.resource_type == "ec2":
            current_config = resource.instance_type
            base_monthly_cost = get_ec2_monthly_cost(resource.instance_type)
            if candidate:
                if candidate.rule_name == "Idle Resource":
                    estimated_savings = base_monthly_cost
                elif candidate.rule_name in ["Oversized Resource", "Underutilized Resource"]:
                    estimated_savings = base_monthly_cost * 0.5
                else:
                    estimated_savings = base_monthly_cost * 0.25

        elif resource.resource_type == "s3":
            latest_size_mb = assessment.telemetry_summary.get("total_size_mb", 0.0)
            latest_size = latest_size_mb * (1024.0 ** 2)
            current_config = f"{latest_size_mb:.2f}MB S3 Standard"
            standard_cost = get_s3_monthly_cost(latest_size)
            glacier_cost = get_s3_glacier_monthly_cost(latest_size)
            if candidate:
                if candidate.rule_name == "Empty Bucket":
                    estimated_savings = standard_cost
                elif candidate.rule_name in ["Inactive Bucket", "Storage Class Optimization"]:
                    estimated_savings = standard_cost - glacier_cost

        elif resource.resource_type == "lambda":
            memory_size = resource.service_metadata.get("memory_size", 128) if resource.service_metadata else 128
            current_config = f"{memory_size}MB Lambda"
            total_inv = assessment.telemetry_summary.get("total_invocations", 0.0)
            avg_dur = assessment.telemetry_summary.get("avg_duration_ms", 100.0)
            monthly_invocations = total_inv * 30.0
            current_cost = get_lambda_monthly_cost(memory_size, monthly_invocations, avg_dur)
            downscaled_cost = get_lambda_monthly_cost(128, monthly_invocations, avg_dur)
            if candidate:
                if candidate.rule_name == "Unused Function":
                    estimated_savings = current_cost
                elif candidate.rule_name == "Memory Optimization":
                    estimated_savings = current_cost - downscaled_cost

        business_context = BusinessContext(
            environment=env,
            resource_tags=tags,
            estimated_savings=estimated_savings,
            current_configuration=current_config,
            resource_criticality=criticality,
            service_type=resource.resource_type,
            organizational_constraints={"allowed_regions": settings.ALLOWED_REGIONS}
        )

        return self.generate_recommendations_from_dtos(resource, candidate, assessment, business_context)

    @abstractmethod
    def generate_recommendations_from_dtos(
        self,
        resource: CloudResource,
        candidate: Optional[OptimizationCandidate],
        assessment: ResourceAssessment,
        business_context: BusinessContext
    ) -> dict:
        pass


class EC2RecommendationStrategy(BaseRecommendationStrategy):
    def generate_recommendations_from_dtos(
        self,
        resource: CloudResource,
        candidate: Optional[OptimizationCandidate],
        assessment: ResourceAssessment,
        business_context: BusinessContext
    ) -> dict:
        candidate_id = candidate.id if candidate else None
        
        # 1. Check current resource state
        if resource.state.lower() == "stopped":
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": business_context.current_configuration,
                "reason": "Instance is currently stopped. No cost savings available.",
                "factor_contribution": "Running Hours Context | Instance State (stopped): Supports Keep Running"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Keep Running",
                "rank_priority": 5,
                "savings": 0.0,
                "confidence_score": 1.0,
                "risk_level": "Low",
                "rationale": rationale_json
            }

        # 2. Enforce Performance Risk Guardrail (continuous risk score > 0.70)
        if assessment.performance_risk_score > 0.70:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"Aggressive optimization action suppressed due to High Performance Risk Score of {assessment.performance_risk_score:.1f}.",
                "factor_contribution": f"Performance Risk Score ({assessment.performance_risk_score:.1f}) > 70.0: Supressed to Manual Review"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": business_context.estimated_savings,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 3. Enforce Confidence Score Guardrail (confidence < threshold)
        if assessment.confidence < settings.CONFIDENCE_THRESHOLD:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"Low-confidence technical assessment ({assessment.confidence:.2f} < threshold {settings.CONFIDENCE_THRESHOLD:.2f}) routed to manual review.",
                "factor_contribution": f"Assessment Confidence ({assessment.confidence:.2f}) below threshold: Routed to Manual Review"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": business_context.estimated_savings,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 4. Normal active candidate evaluation
        if candidate:
            # Environment Protection Guardrail
            if business_context.environment.lower() == "production" and assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Manual Operator Review",
                    "reason": "Production environment protection guardrail triggered. Stop instance action requires manual review.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}) | Env (Production): Prevents Auto-Stop"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Manual Review",
                    "rank_priority": 3,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "High",
                    "rationale": rationale_json
                }

            # Stop vs Resize action
            if assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Stop Instance",
                    "reason": f"Underutilized idle resource with Optimization Potential of {assessment.optimization_potential_score:.2f}. Stop instance to save 100% running cost.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}): Supports Stop | Env ({business_context.environment}): Allowed"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Stop",
                    "rank_priority": 1,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "Low",
                    "rationale": rationale_json
                }

            elif assessment.optimization_potential_score >= 0.60:
                current_type = (resource.instance_type or "").lower()
                if current_type in ["t3.micro", "t2.micro", "t3.nano", "t2.nano", "t1.micro"]:
                    rationale_json = json.dumps({
                        "telemetry_used": assessment.telemetry_used_str,
                        "current_configuration": business_context.current_configuration,
                        "recommended_configuration": business_context.current_configuration,
                        "reason": f"Instance is already at the smallest supported instance type ({business_context.current_configuration}). Resize is not available.",
                        "factor_contribution": "Instance at Minimum Size: Resize Protection Triggered"
                    })
                    return {
                        "candidate_id": candidate_id,
                        "decision": "Recommend Keep Running",
                        "rank_priority": 5,
                        "savings": 0.0,
                        "confidence_score": 1.0,
                        "risk_level": "Low",
                        "rationale": rationale_json
                    }
                recommended_size = "t3.micro"
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": f"{recommended_size} (Resize)",
                    "reason": f"Instance is oversized based on Optimization Potential of {assessment.optimization_potential_score:.1f}%. Resize instance to save 50% monthly cost.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.1f}): Supports Resize"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Resize",
                    "rank_priority": 2,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "Medium",
                    "rationale": rationale_json
                }

        # 5. Default keep running case
        rationale_json = json.dumps({
            "telemetry_used": assessment.telemetry_used_str,
            "current_configuration": business_context.current_configuration,
            "recommended_configuration": business_context.current_configuration,
            "reason": "Resource exhibits optimal utilization patterns. Keep running.",
            "factor_contribution": "Resource utilization within normal limits: Supports Keep Running"
        })
        return {
            "candidate_id": candidate_id,
            "decision": "Recommend Keep Running",
            "rank_priority": 5,
            "savings": 0.0,
            "confidence_score": 1.0,
            "risk_level": "Low",
            "rationale": rationale_json
        }


class S3RecommendationStrategy(BaseRecommendationStrategy):
    def generate_recommendations_from_dtos(
        self,
        resource: CloudResource,
        candidate: Optional[OptimizationCandidate],
        assessment: ResourceAssessment,
        business_context: BusinessContext
    ) -> dict:
        candidate_id = candidate.id if candidate else None

        # 1. Enforce Performance Risk Guardrail (continuous risk score > 0.70)
        if assessment.performance_risk_score > 0.70:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"S3 optimization suppressed due to High Performance Risk Score ({assessment.performance_risk_score:.1f}). Active API requests detected.",
                "factor_contribution": f"Performance Risk Score ({assessment.performance_risk_score:.1f}) > 70.0: Requires manual validation"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": 0.0,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 2. Enforce Confidence Score Guardrail (confidence < threshold)
        if assessment.confidence < settings.CONFIDENCE_THRESHOLD:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"Low-confidence S3 assessment ({assessment.confidence:.2f} < threshold {settings.CONFIDENCE_THRESHOLD:.2f}) routed to manual review.",
                "factor_contribution": f"Confidence ({assessment.confidence:.2f}) below threshold: Routed to Manual Review"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": 0.0,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 3. Normal active candidate evaluation
        if candidate:
            # Environment Protection Guardrail (Deletes)
            if business_context.environment.lower() == "production" and assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Manual Operator Review",
                    "reason": "Production environment protection guardrail triggered. Empty bucket deletion requires manual review.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}) | Env (Production): Prevents Auto-Delete"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Manual Review",
                    "rank_priority": 3,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "High",
                    "rationale": rationale_json
                }

            if assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Delete Bucket",
                    "reason": "S3 bucket is empty and contains 0 objects. Delete the bucket to reduce management overhead.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}): Supports Delete"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Delete Bucket",
                    "rank_priority": 1,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "High",
                    "rationale": rationale_json
                }

            elif assessment.optimization_potential_score >= 0.60:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Glacier Flexible Retrieval",
                    "reason": f"S3 bucket has large size and low read/write request volume. Transition to Glacier storage.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.1f}): Supports Glacier transition"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Glacier Transition",
                    "rank_priority": 2,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "Medium",
                    "rationale": rationale_json
                }

        # 4. Default keep running case
        rationale_json = json.dumps({
            "telemetry_used": assessment.telemetry_used_str,
            "current_configuration": business_context.current_configuration,
            "recommended_configuration": business_context.current_configuration,
            "reason": "S3 bucket is active and size is within normal operating limits.",
            "factor_contribution": "Optimal size/access profile: Supports Standard storage class"
        })
        return {
            "candidate_id": candidate_id,
            "decision": "Recommend Keep Running",
            "rank_priority": 5,
            "savings": 0.0,
            "confidence_score": 1.0,
            "risk_level": "Low",
            "rationale": rationale_json
        }


class LambdaRecommendationStrategy(BaseRecommendationStrategy):
    def generate_recommendations_from_dtos(
        self,
        resource: CloudResource,
        candidate: Optional[OptimizationCandidate],
        assessment: ResourceAssessment,
        business_context: BusinessContext
    ) -> dict:
        candidate_id = candidate.id if candidate else None

        # 1. Enforce Performance Risk Guardrail (continuous risk score > 0.70)
        if assessment.performance_risk_score > 0.70:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"Lambda optimization action suppressed due to High Performance Risk Score ({assessment.performance_risk_score:.1f}) representing elevated error rates or duration timeouts.",
                "factor_contribution": f"Performance Risk Score ({assessment.performance_risk_score:.1f}) > 70.0: Requires manual review"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": 0.0,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 2. Enforce Confidence Score Guardrail (confidence < threshold)
        if assessment.confidence < settings.CONFIDENCE_THRESHOLD:
            rationale_json = json.dumps({
                "telemetry_used": assessment.telemetry_used_str,
                "current_configuration": business_context.current_configuration,
                "recommended_configuration": "Manual Operator Review",
                "reason": f"Low-confidence Lambda assessment ({assessment.confidence:.2f} < threshold {settings.CONFIDENCE_THRESHOLD:.2f}) routed to manual review.",
                "factor_contribution": f"Confidence ({assessment.confidence:.2f}) below threshold: Routed to Manual Review"
            })
            return {
                "candidate_id": candidate_id,
                "decision": "Recommend Manual Review",
                "rank_priority": 3,
                "savings": 0.0,
                "confidence_score": assessment.confidence,
                "risk_level": "High",
                "rationale": rationale_json
            }

        # 3. Normal active candidate evaluation
        if candidate:
            # Environment Protection Guardrail (Deletes)
            if business_context.environment.lower() == "production" and assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Manual Operator Review",
                    "reason": "Production environment protection guardrail triggered. Unused Lambda function deletion requires manual review.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}) | Env (Production): Prevents Auto-Delete"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Manual Review",
                    "rank_priority": 3,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "High",
                    "rationale": rationale_json
                }

            if assessment.optimization_potential_score >= 0.90:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "Delete Function",
                    "reason": "Lambda function has not been invoked in the last 24 hours. Delete unused function.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.2f}): Supports Delete"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Delete Function",
                    "rank_priority": 1,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "High",
                    "rationale": rationale_json
                }

            elif assessment.optimization_potential_score >= 0.60:
                rationale_json = json.dumps({
                    "telemetry_used": assessment.telemetry_used_str,
                    "current_configuration": business_context.current_configuration,
                    "recommended_configuration": "128MB Memory Allocation",
                    "reason": f"Lambda function is provisioned with high memory configuration but uses low peak memory. Downscale memory allocation.",
                    "factor_contribution": f"Optimization Potential ({assessment.optimization_potential_score:.1f}): Supports memory downscale"
                })
                return {
                    "candidate_id": candidate_id,
                    "decision": "Recommend Memory Downscale",
                    "rank_priority": 2,
                    "savings": business_context.estimated_savings,
                    "confidence_score": assessment.confidence,
                    "risk_level": "Medium",
                    "rationale": rationale_json
                }

        # 4. Default keep running case
        rationale_json = json.dumps({
            "telemetry_used": assessment.telemetry_used_str,
            "current_configuration": business_context.current_configuration,
            "recommended_configuration": business_context.current_configuration,
            "reason": "Lambda function is active and memory footprint is optimal.",
            "factor_contribution": "Function is active and configuration size matches footprint"
        })
        return {
            "candidate_id": candidate_id,
            "decision": "Recommend Keep Running",
            "rank_priority": 5,
            "savings": 0.0,
            "confidence_score": 1.0,
            "risk_level": "Low",
            "rationale": rationale_json
        }

# Register strategies to ServiceRegistry
ServiceRegistry.register_strategy("ec2", EC2RecommendationStrategy)
ServiceRegistry.register_strategy("s3", S3RecommendationStrategy)
ServiceRegistry.register_strategy("lambda", LambdaRecommendationStrategy)
