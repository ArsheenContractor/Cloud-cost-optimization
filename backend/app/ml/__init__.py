from app.ml.config import DatasetConfig
from app.ml.metadata import DatasetMetadata
from app.ml.registry import DatasetRegistry

# Auto-import dataset builders to trigger self-registration in the registry
import app.ml.dataset.ec2_builder
import app.ml.dataset.s3_builder
import app.ml.dataset.lambda_builder
