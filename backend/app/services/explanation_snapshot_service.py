from sqlalchemy.orm import Session
from typing import List
from app.models import CloudResource, OptimizationDecision, ExplanationSnapshot
from app.schemas import AssessmentSnapshotDTO

class ExplanationSnapshotService:
    @staticmethod
    def persist_snapshot(db: Session, resource: CloudResource, decisions: List[OptimizationDecision], assessment_dto: AssessmentSnapshotDTO):
        primary_dec = next((d for d in decisions if d.is_primary), None)
        if not primary_dec:
            return

        # 1. Compile alternative comparison data (Simplified alternatives without redundant SHAP data)
        def extract_stacked_factor_scores(scoring_details) -> dict:
            if not scoring_details:
                return {"cost_savings": 0.0, "safety": 0.0, "feasibility": 0.0, "confidence": 0.0}
            import json
            if isinstance(scoring_details, str):
                try:
                    scoring_details = json.loads(scoring_details)
                except Exception:
                    return {"cost_savings": 0.0, "safety": 0.0, "feasibility": 0.0, "confidence": 0.0}
            if not isinstance(scoring_details, dict):
                return {"cost_savings": 0.0, "safety": 0.0, "feasibility": 0.0, "confidence": 0.0}
            factors = scoring_details.get("factors", {})
            weights = scoring_details.get("weights", {})
            return {
                "cost_savings": round(float(factors.get("cost_savings", 0.0)) * float(weights.get("cost_savings", 0.25)), 4),
                "safety": round(float(factors.get("performance_safety", 0.0)) * float(weights.get("performance_safety", 0.25)), 4),
                "feasibility": round(float(factors.get("operational_feasibility", 0.0)) * float(weights.get("operational_feasibility", 0.25)), 4),
                "confidence": round(float(factors.get("decision_confidence", 0.0)) * float(weights.get("decision_confidence", 0.25)), 4)
            }

        alternatives = []
        for d in decisions:
            alternatives.append({
                "decision": d.decision,
                "rank_order": d.rank_order,
                "decision_score": d.decision_score,
                "decision_score_breakdown": d.scoring_details,
                "is_primary": d.is_primary,
                "is_policy_compliant": d.is_policy_compliant,
                "estimated_monthly_savings": d.estimated_monthly_savings,
                "risk_level": d.risk_level,
                "rationale": d.rationale,
                "stacked_factor_scores": extract_stacked_factor_scores(d.scoring_details)
            })

        # 2. Create immutable snapshot row (Append-Only)
        snapshot = ExplanationSnapshot(
            decision_id=primary_dec.id,
            resource_id=resource.resource_id,
            resource_type=resource.resource_type,
            recommendation_reasoning=primary_dec.rationale,
            decision_score=primary_dec.decision_score,
            decision_score_breakdown=primary_dec.scoring_details,
            expected_savings=primary_dec.estimated_monthly_savings,
            business_impact={
                "environment": resource.tags.get("Environment", "unknown") if resource.tags else "unknown",
                "criticality": "High" if resource.tags and resource.tags.get("Environment") == "production" else "Standard",
                "risk_level": primary_dec.risk_level
            },
            decision_confidence=primary_dec.confidence_score,
            model_version=assessment_dto.model_version,
            decision_strategy_version=primary_dec.decision_strategy_version,
            features_snapshot=assessment_dto.features_snapshot,
            shap_summary=assessment_dto.shap_summary,  # Full SHAP is stored for the primary decision only
            alternative_rankings=alternatives          # Alternatives only store score metrics/rationales
        )
        db.add(snapshot)
        db.flush()
