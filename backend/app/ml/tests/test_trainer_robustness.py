import os
import shutil
import json
import unittest
import pandas as pd
from app.ml.config import TrainingConfig
from app.ml.training.trainer import ModelTrainer, ModelTrainingError
from app.ml.inference.inference_pipeline import OfflineInferencePipeline

class TestModelTrainerRobustness(unittest.TestCase):
    def setUp(self):
        self.temp_dir = "./test_robustness_temp"
        self.models_dir = "./test_robustness_models"
        
        for d in [self.temp_dir, self.models_dir]:
            if os.path.exists(d):
                shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d, exist_ok=True)

        self.config = TrainingConfig(
            max_depth=2,
            learning_rate=0.1,
            n_estimators=5,
            model_version="1.0.0",
            output_location=self.models_dir
        )
        self.features = ["cpu_util_mean", "cpu_util_max"]

    def tearDown(self):
        for d in [self.temp_dir, self.models_dir]:
            if os.path.exists(d):
                shutil.rmtree(d, ignore_errors=True)

    def _create_split_files(self, service: str, train_profiles: list, val_profiles: list, test_profiles: list):
        mock_paths = {}
        splits_data = {"train": train_profiles, "val": val_profiles, "test": test_profiles}

        for split, profiles in splits_data.items():
            feat_rows = []
            lbl_rows = []
            for i, prof in enumerate(profiles):
                res_id = f"res-{service}-{i}"
                win_time = f"2026-07-15T{i:02d}:00:00+00:00"
                feat_rows.append({
                    "resource_id": res_id,
                    "window_end_time": win_time,
                    "cpu_util_mean": 10.0 + i,
                    "cpu_util_max": 20.0 + i
                })
                lbl_rows.append({
                    "resource_id": res_id,
                    "window_end_time": win_time,
                    "utilization_profile": prof,
                    "optimization_potential": 0.5,
                    "performance_risk": 0.1
                })

            feat_csv = os.path.join(self.temp_dir, f"dataset_{service}_{split}.csv")
            lbl_csv = os.path.join(self.temp_dir, f"labels_{service}_{split}.csv")
            pd.DataFrame(feat_rows).to_csv(feat_csv, index=False)
            pd.DataFrame(lbl_rows).to_csv(lbl_csv, index=False)
            mock_paths[f"{split}_feat"] = feat_csv
            mock_paths[f"{split}_lbl"] = lbl_csv

        return mock_paths

    def test_single_class_training_error(self):
        """Asserts ModelTrainingError is raised with clear message when training split has only 1 class."""
        # Single class 'Inactive' across all training rows
        train_p = ["Inactive"] * 10
        val_p = ["Inactive"] * 5
        test_p = ["Inactive"] * 5
        
        paths = self._create_split_files("ec2", train_p, val_p, test_p)
        trainer = ModelTrainer("ec2", self.features, self.config)

        with self.assertRaises(ModelTrainingError) as ctx:
            trainer.run_training(
                paths["train_feat"], paths["train_lbl"],
                paths["val_feat"], paths["val_lbl"],
                paths["test_feat"], paths["test_lbl"]
            )

        err_msg = str(ctx.exception)
        self.assertIn("fewer than 2 distinct classes", err_msg)
        self.assertIn("Inactive", err_msg)
        print(f"\n[OK] Single-class validation correctly raised ModelTrainingError: {err_msg}")

    def test_partial_class_dynamic_remapping(self):
        """Asserts dynamic contiguous remapping, metadata JSON recording, and prediction decoding on partial-class data."""
        # 3 out of 5 classes present in train: Inactive, Steady, Bursty
        train_p = ["Inactive", "Steady", "Bursty"] * 4  # 12 rows
        val_p = ["Inactive", "Steady", "Bursty"] * 2
        test_p = ["Inactive", "Steady", "Bursty"] * 2

        paths = self._create_split_files("ec2", train_p, val_p, test_p)
        trainer = ModelTrainer("ec2", self.features, self.config)

        results = trainer.run_training(
            paths["train_feat"], paths["train_lbl"],
            paths["val_feat"], paths["val_lbl"],
            paths["test_feat"], paths["test_lbl"]
        )

        self.assertIn("utilization_profile", results)
        meta_path = results["utilization_profile"]["metadata_path"]
        self.assertTrue(os.path.exists(meta_path))

        with open(meta_path, "r") as f:
            meta = json.load(f)

        # Verify present_classes, missing_classes, class_mapping in metadata
        self.assertIn("present_classes", meta)
        self.assertIn("missing_classes", meta)
        self.assertIn("class_mapping", meta)

        self.assertEqual(meta["present_classes"], ["Inactive", "Steady", "Bursty"])
        self.assertEqual(meta["missing_classes"], ["Low_Utility", "Cyclic"])
        self.assertEqual(meta["class_mapping"], {"Inactive": 0, "Steady": 1, "Bursty": 2})
        
        # Verify confusion matrix classes_order
        self.assertEqual(meta["evaluation_metrics"]["classes_order"], ["Inactive", "Steady", "Bursty"])

        # Test downstream decoding compatibility via OfflineInferencePipeline
        eval_reports_dir = os.path.join(self.temp_dir, "eval_reports")
        preds_dir = os.path.join(self.temp_dir, "preds")
        os.makedirs(eval_reports_dir, exist_ok=True)
        os.makedirs(preds_dir, exist_ok=True)

        pipeline = OfflineInferencePipeline("ec2", self.models_dir, eval_reports_dir, preds_dir)
        df_test = pd.read_csv(paths["test_feat"])
        batch_res = pipeline.run_batch_inference(df_test, self.config.model_version)

        self.assertEqual(len(batch_res.predictions), len(df_test))
        for pred in batch_res.predictions:
            # Decoded class must be one of the present classes
            self.assertIn(pred.utilization_profile.predicted_class, ["Inactive", "Steady", "Bursty"])
            # All canonical classes should be present in probabilities dict
            self.assertIn("Inactive", pred.utilization_profile.probabilities)
            self.assertIn("Low_Utility", pred.utilization_profile.probabilities)

        print("\n[OK] Partial-class dataset dynamic remapping and decoding verified successfully.")

if __name__ == "__main__":
    unittest.main()
