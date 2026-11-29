import os
import shutil
import json
import csv
from datetime import datetime, timezone
from app.ml.config import DatasetConfig
from app.ml.metadata import DatasetMetadata
from app.ml.registry import DatasetRegistry, DatasetRegistryException
from app.ml.export.csv_exporter import CSVDatasetExporter
from app.ml.export.parquet_exporter import ParquetDatasetExporter
from app.ml.dataset.ec2_builder import EC2DatasetBuilder
from app.ml.dataset.s3_builder import S3DatasetBuilder
from app.ml.dataset.lambda_builder import LambdaDatasetBuilder

def run_verification():
    print("=== Sprint 8B.1: Dataset Infrastructure Verification ===")
    
    # 1. Test Configuration Loading
    print("\n1. Testing Configuration Loading...")
    config = DatasetConfig(
        observation_window_value=14,
        observation_window_unit="days",
        observation_stride_value=24,
        observation_stride_unit="hours",
        dataset_version="1.0.0",
        feature_version="1.0.0",
        export_format="csv",
        output_location="./test_datasets_output"
    )
    assert config.observation_window_value == 14
    assert config.observation_window_unit == "days"
    assert config.observation_stride_value == 24
    assert config.observation_stride_unit == "hours"
    assert config.export_format == "csv"
    assert config.output_location == "./test_datasets_output"
    print("[OK] Configuration loaded correctly.")

    # 2. Test Builder Registration and Resolution
    print("\n2. Testing Builder Registration & Resolution...")
    
    # Verify auto-registration of EC2, S3, and Lambda builders
    ec2_builder_cls = DatasetRegistry.get_builder("ec2")
    assert ec2_builder_cls == EC2DatasetBuilder
    
    s3_builder_cls = DatasetRegistry.get_builder("s3")
    assert s3_builder_cls == S3DatasetBuilder
    
    lambda_builder_cls = DatasetRegistry.get_builder("lambda")
    assert lambda_builder_cls == LambdaDatasetBuilder
    print("[OK] Auto-registration verified successfully.")

    # Verify duplicate registration prevention
    try:
        DatasetRegistry.register("ec2", EC2DatasetBuilder)
        raise AssertionError("Duplicate registration should have raised an exception.")
    except DatasetRegistryException as e:
        print(f"[OK] Duplicate registration prevention verified: {str(e)}")

    # Verify clear error for unknown service types
    try:
        DatasetRegistry.get_builder("rds")
        raise AssertionError("Requesting unknown service type rds should have raised an exception.")
    except DatasetRegistryException as e:
        assert "rds" in str(e)
        assert "ec2" in str(e)
        print(f"[OK] Unknown service type error verified: {str(e)}")

    # 3. Test Exporters
    print("\n3. Testing CSV and Parquet Exporters...")
    csv_exporter = CSVDatasetExporter()
    parquet_exporter = ParquetDatasetExporter()
    
    # Verify Parquet exporter throws NotImplementedError
    metadata_tpl = DatasetMetadata(
        dataset_version="1.0.0",
        feature_version="1.0.0",
        dataset_schema_version="1.0.0",
        generation_timestamp=datetime.now(timezone.utc),
        observation_window_value=14,
        observation_window_unit="days",
        observation_stride_value=24,
        observation_stride_unit="hours",
        dataset_split="train",
        service_type="ec2",
        features_list=["cpu_util", "mem_util"],
        label_columns=["is_idle"]
    )
    
    try:
        parquet_exporter.export([], config, metadata_tpl)
        raise AssertionError("Parquet exporter should raise NotImplementedError.")
    except NotImplementedError as e:
        print(f"[OK] ParquetExporter stub verified: {str(e)}")

    # Ensure output location is clean
    if os.path.exists(config.output_location):
        shutil.rmtree(config.output_location)

    # 4. Test Empty Dataset Export
    print("\n4. Testing Empty Dataset Export...")
    empty_metadata = DatasetMetadata(
        dataset_version="1.0.0",
        feature_version="1.0.0",
        dataset_schema_version="1.0.0",
        generation_timestamp=datetime.now(timezone.utc),
        observation_window_value=14,
        observation_window_unit="days",
        observation_stride_value=24,
        observation_stride_unit="hours",
        dataset_split="train",
        service_type="ec2",
        features_list=["cpu_util", "mem_util"],
        label_columns=["is_idle"]
    )
    
    csv_path = csv_exporter.export([], config, empty_metadata)
    assert os.path.exists(csv_path)
    print(f"[OK] CSV file generated: {csv_path}")
    
    # Verify CSV content contains header-only
    with open(csv_path, mode="r") as f:
        lines = f.readlines()
        assert len(lines) == 1
        assert lines[0].strip() == "cpu_util,mem_util,is_idle"
    print("[OK] CSV headers written correctly for empty dataset.")

    # Verify JSON metadata generated correctly for empty dataset
    meta_path = os.path.join(config.output_location, "dataset_ec2_train_metadata.json")
    assert os.path.exists(meta_path)
    with open(meta_path, mode="r") as f:
        meta_json = json.load(f)
        assert meta_json["row_count"] == 0
        assert meta_json["dataset_schema"]["cpu_util"] == "unknown"
        assert meta_json["dataset_schema"]["mem_util"] == "unknown"
        assert meta_json["dataset_schema"]["is_idle"] == "unknown"
    print("[OK] Companion metadata JSON verified for empty dataset (row_count=0, unknown types).")

    # 5. Test Single-Row Dataset Export
    print("\n5. Testing Single-Row Dataset Export...")
    single_row_metadata = DatasetMetadata(
        dataset_version="1.0.0",
        feature_version="1.0.0",
        dataset_schema_version="1.0.0",
        generation_timestamp=datetime.now(timezone.utc),
        observation_window_value=14,
        observation_window_unit="days",
        observation_stride_value=24,
        observation_stride_unit="hours",
        dataset_split="validation",
        service_type="ec2",
        features_list=["cpu_util", "mem_util"],
        label_columns=["is_idle"]
    )
    
    single_row_data = [
        {"cpu_util": 12.5, "mem_util": 45.2, "is_idle": False}
    ]
    
    csv_path_sr = csv_exporter.export(single_row_data, config, single_row_metadata)
    assert os.path.exists(csv_path_sr)
    
    # Verify CSV content contains header + 1 row
    with open(csv_path_sr, mode="r") as f:
        lines = f.readlines()
        assert len(lines) == 2
        assert lines[0].strip() == "cpu_util,mem_util,is_idle"
        assert lines[1].strip() == "12.5,45.2,False"
    print("[OK] CSV content written correctly for single-row dataset.")

    # Verify JSON metadata generated correctly for single-row dataset (with schema recording)
    meta_path_sr = os.path.join(config.output_location, "dataset_ec2_validation_metadata.json")
    assert os.path.exists(meta_path_sr)
    with open(meta_path_sr, mode="r") as f:
        meta_json_sr = json.load(f)
        assert meta_json_sr["row_count"] == 1
        assert meta_json_sr["dataset_schema"]["cpu_util"] == "float"
        assert meta_json_sr["dataset_schema"]["mem_util"] == "float"
        assert meta_json_sr["dataset_schema"]["is_idle"] == "bool"
    print("[OK] Companion metadata JSON verified for single-row dataset (row_count=1, proper types).")

    # 6. Verify Builder NotImplementedError
    print("\n6. Testing Builder Interface NotImplementedError...")
    # Initialize dummy db session and builder
    ec2_builder = ec2_builder_cls(db=None, config=config, exporter=csv_exporter)
    try:
        ec2_builder.generate_dataset("train")
        raise AssertionError("Builder should raise NotImplementedError in Sprint 8B.1.")
    except NotImplementedError as e:
        assert "belongs to Sprint 8B.2" in str(e)
        print(f"[OK] EC2DatasetBuilder stub verified: {str(e)}")

    # Clean up verification outputs
    if os.path.exists(config.output_location):
        shutil.rmtree(config.output_location)
        
    print("\n=== Verification Successful! All infrastructure checks passed. ===")

if __name__ == "__main__":
    run_verification()
