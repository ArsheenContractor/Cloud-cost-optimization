from typing import Optional
from pydantic import BaseModel, Field

class DatasetConfig(BaseModel):
    observation_window_value: int = Field(default=14, description="Quantity of the observation window lookback duration.")
    observation_window_unit: str = Field(default="days", description="Unit of the observation window duration (e.g., 'hours', 'days', 'weeks').")
    observation_stride_value: int = Field(default=24, description="Quantity of the step stride between dataset samples.")
    observation_stride_unit: str = Field(default="hours", description="Unit of the observation stride (e.g., 'hours', 'days').")
    dataset_version: str = Field(default="1.0.0", description="Semantic version of the generated dataset.")
    feature_version: str = Field(default="1.0.0", description="Semantic version of the features included in the dataset.")
    export_format: str = Field(default="csv", description="Target export file format: 'csv' or 'parquet'.")
    output_location: str = Field(default="./datasets", description="Directory path where output dataset files and metadata will be saved.")
    end_time_anchor: Optional[str] = Field(default=None, description="ISO timestamp anchor to freeze telemetry bounds.")

class LabelConfig(BaseModel):
    label_evaluation_window_value: int = Field(default=7, description="Duration value of future lookforward window.")
    label_evaluation_window_unit: str = Field(default="days", description="Duration unit (e.g., 'days', 'hours').")
    min_future_telemetry_coverage: float = Field(default=0.90, description="Minimum telemetry coverage required in the future window (e.g. 0.90).")
    label_version: str = Field(default="1.0.0", description="Version of the label calculation formulas.")
    label_generation_method: str = Field(default="oracle_future_window", description="Algorithm descriptor.")
    output_location: str = Field(default="./datasets", description="Output path.")

class QualityConfig(BaseModel):
    min_sample_count: int = Field(default=30, description="Minimum number of samples required to train.")
    correlation_threshold: float = Field(default=0.85, description="Pearson/Spearman correlation warning threshold.")
    correlation_method: str = Field(default="pearson", description="Correlation method: 'pearson' or 'spearman'.")
    max_drift_threshold: float = Field(default=0.15, description="Maximum allowable relative difference in mean/std between splits.")
    output_location: str = Field(default="./datasets", description="Output path.")

class TrainingConfig(BaseModel):
    max_depth: int = Field(default=6, description="Maximum tree depth for XGBoost.")
    learning_rate: float = Field(default=0.1, description="Step size shrinkage used to prevent overfitting.")
    n_estimators: int = Field(default=100, description="Number of boosting rounds.")
    model_version: str = Field(default="1.0.0", description="Version of the trained models.")
    output_location: str = Field(default="./models", description="Output directory path where trained models are saved.")

class EvaluationConfig(BaseModel):
    min_accuracy: float = Field(default=0.75, description="Minimum classification accuracy threshold.")
    min_f1_macro: float = Field(default=0.70, description="Minimum macro F1-score threshold.")
    max_rmse: float = Field(default=0.20, description="Maximum regression RMSE threshold.")
    max_mae: float = Field(default=0.15, description="Maximum regression MAE threshold.")
    min_r2: float = Field(default=0.40, description="Minimum regression R2 score threshold.")
    max_overfit_gap_pct: float = Field(default=0.15, description="Max allowable relative difference before overfitting warning.")
    models_location: str = Field(default="./models", description="Location of trained models.")
    datasets_location: str = Field(default="./datasets", description="Location of dataset splits.")
    output_location: str = Field(default="./evaluation_reports", description="Output directory path for reports.")


