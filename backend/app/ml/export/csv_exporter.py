import csv
import os
from typing import List, Dict, Any
from app.ml.config import DatasetConfig
from app.ml.metadata import DatasetMetadata
from app.ml.export.base_exporter import DatasetExporter

class CSVDatasetExporter(DatasetExporter):
    def export(self, data: List[Dict[str, Any]], config: DatasetConfig, metadata: DatasetMetadata) -> str:
        """
        Exports the dataset to a CSV file in the configured location.
        Also automatically generates the sidecar metadata JSON file.
        """
        os.makedirs(config.output_location, exist_ok=True)
        filename = f"dataset_{metadata.service_type}_{metadata.dataset_split}.csv"
        filepath = os.path.join(config.output_location, filename)
        
        # Base headers for resource identification and timing
        base_headers = ["resource_id", "window_start_time", "window_end_time"]
        
        # Headers are a combination of features and labels
        headers = base_headers + list(metadata.features_list) + list(metadata.label_columns)
        
        # If headers are not predefined but data exists, extract them from the first record
        if not metadata.features_list and not metadata.label_columns and data:
            headers = list(data[0].keys())
            
        with open(filepath, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            if data:
                writer.writerows(data)
                
        # Update row count in metadata
        metadata.row_count = len(data)
        
        # Dynamically map the schema to metadata for version compatibility
        if not metadata.dataset_schema and data:
            metadata.dataset_schema = {k: type(v).__name__ for k, v in data[0].items()}
        elif not metadata.dataset_schema and headers:
            # If dataset is empty, map headers to 'unknown' type
            metadata.dataset_schema = {h: "unknown" for h in headers}
            
        # Write metadata JSON companion file
        self.write_metadata_file(config, metadata)
        
        return os.path.abspath(filepath)
