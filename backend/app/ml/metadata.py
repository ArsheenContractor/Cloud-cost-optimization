from datetime import datetime
from pydantic import BaseModel, Field
from typing import Optional, Dict, List

class DatasetMetadata(BaseModel):
    dataset_version: str = Field(..., description="Semantic version of the generated dataset.")
    feature_version: str = Field(..., description="Semantic version of the features included in the dataset.")
    dataset_schema_version: str = Field(default="1.0.0", description="Version of the dataset schema specification.")
    generation_timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp when the dataset was generated.")
    observation_window_value: int = Field(..., description="Quantity of the observation window.")
    observation_window_unit: str = Field(..., description="Unit of the observation window.")
    observation_stride_value: int = Field(..., description="Quantity of the observation stride.")
    observation_stride_unit: str = Field(..., description="Unit of the observation stride.")
    dataset_split: str = Field(..., description="The split name, e.g., 'train', 'validation', 'test'.")
    service_type: str = Field(..., description="The AWS service type, e.g., 'ec2', 's3', 'lambda'.")
    row_count: int = Field(default=0, description="Total number of records/rows in the dataset.")
    feature_count: int = Field(default=0, description="Total number of features in the dataset.")
    features_list: List[str] = Field(default_factory=list, description="List of feature column names.")
    label_columns: List[str] = Field(default_factory=list, description="List of target label column names.")
    dataset_schema: Optional[Dict[str, str]] = Field(default=None, description="Optional mapping of column names to data types (e.g. {'cpu_util': 'float'}) for schema compatibility.")
