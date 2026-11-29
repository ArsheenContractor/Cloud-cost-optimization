from pydantic import BaseModel, Field
from typing import Dict, List, Optional

class TargetPrediction(BaseModel):
    predicted_value: float = Field(..., description="Predicted continuous value for regressors.")
    error_mae_ref: float = Field(..., description="Baseline MAE reference from evaluation reports.")
    error_rmse_ref: float = Field(..., description="Baseline RMSE reference from evaluation reports.")

class UtilizationProfilePrediction(BaseModel):
    predicted_class: str = Field(..., description="Decoded class name (e.g., Inactive, Steady).")
    probabilities: Dict[str, float] = Field(..., description="Probability distribution across all classes.")

class ResourcePredictionResult(BaseModel):
    resource_id: str
    window_end_time: str
    utilization_profile: UtilizationProfilePrediction
    optimization_potential: TargetPrediction
    performance_risk: TargetPrediction
    model_provenance: Dict[str, Dict[str, str]] = Field(..., description="Mapping of target -> {model_version, model_file} for strict traceability.")
    inference_timestamp: str
    warnings: List[str]

class BatchInferenceSummary(BaseModel):
    total_rows_processed: int
    successful_predictions: int
    rows_with_warnings: int
    failed_rows: int
    inference_timestamp: str

class ServiceBatchInferenceResult(BaseModel):
    service_type: str
    summary: BatchInferenceSummary
    predictions: List[ResourcePredictionResult]
