import os
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from app.ml.config import DatasetConfig
from app.ml.metadata import DatasetMetadata

class DatasetExporter(ABC):
    @abstractmethod
    def export(self, data: List[Dict[str, Any]], config: DatasetConfig, metadata: DatasetMetadata) -> str:
        """
        Exports the dataset to the location specified in config.
        Returns the absolute file path of the exported dataset.
        """
        pass

    def write_metadata_file(self, config: DatasetConfig, metadata: DatasetMetadata) -> str:
        """
        Writes a companion JSON file containing metadata.
        Returns the absolute path of the written JSON file.
        """
        os.makedirs(config.output_location, exist_ok=True)
        filename = f"dataset_{metadata.service_type}_{metadata.dataset_split}_metadata.json"
        filepath = os.path.join(config.output_location, filename)
        
        # Serialize metadata using Pydantic's model_dump_json()
        with open(filepath, "w") as f:
            f.write(metadata.model_dump_json(indent=2))
        
        return os.path.abspath(filepath)
