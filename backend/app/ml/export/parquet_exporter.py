import os
import pandas as pd
from typing import List, Dict, Any
from app.ml.config import DatasetConfig
from app.ml.metadata import DatasetMetadata
from app.ml.export.base_exporter import DatasetExporter

class ParquetDatasetExporter(DatasetExporter):
    def export(self, data: List[Dict[str, Any]], config: DatasetConfig, metadata: DatasetMetadata) -> str:
        """
        Exports the dataset to a Parquet file in the configured location.
        Also automatically generates the sidecar metadata JSON file.
        """
        os.makedirs(config.output_location, exist_ok=True)
        filename = f"dataset_{metadata.service_type}_{metadata.dataset_split}.parquet"
        filepath = os.path.join(config.output_location, filename)
        
        base_headers = ["resource_id", "window_start_time", "window_end_time"]
        headers = base_headers + list(metadata.features_list) + list(metadata.label_columns)
        
        if not data:
            df = pd.DataFrame(columns=headers)
        else:
            df = pd.DataFrame(data)
            for col in headers:
                if col not in df.columns:
                    df[col] = None
            if headers:
                cols_to_use = [c for c in headers if c in df.columns]
                df = df[cols_to_use]
                
        # Write to Parquet using PyArrow engine
        df.to_parquet(filepath, engine="pyarrow", index=False)
        
        # Update row count in metadata
        metadata.row_count = len(df)
        
        # Dynamically map the schema to metadata for version compatibility
        if not metadata.dataset_schema:
            metadata.dataset_schema = {col: str(df[col].dtype) for col in df.columns}
            
        # Write metadata JSON companion file
        self.write_metadata_file(config, metadata)
        
        return os.path.abspath(filepath)
