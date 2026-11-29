# Model Explainability Report - AWS S3 (PERFORMANCE_RISK)

This report provides the global feature importances and sample local prediction breakdowns calculated using SHAP (SHapley Additive exPlanations) for the trained model.

---

## 1. Global Feature Importance (Test Split)

The following table lists the mean absolute SHAP value for each feature across all samples in the test split, sorted in descending order of impact.

| Feature Name | Mean Absolute SHAP Value |
| :--- | :--- |
| bucket_size_mb_mean | 0.041457 |
| objects_count_mean | 0.000000 |
| region | 0.000000 |

---

## 2. Local Prediction Breakdowns (Sample Walkthroughs)

This section traces sample test split predictions, displaying the SHAP baseline expected value, the final prediction, and the top features driving the output.

### Sample 1: Resource `res-s3-0` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.190013
*   **Predicted Value:** 0.1272
*   **Reconstructed Prediction (sum):** 0.1272
*   **Evaluation Error Reference:** MAE = 0.0450, RMSE = 0.0650

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| bucket_size_mb_mean | 10.0 | -0.062789 |


### Sample 2: Resource `res-s3-1` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.190013
*   **Predicted Value:** 0.1272
*   **Reconstructed Prediction (sum):** 0.1272
*   **Evaluation Error Reference:** MAE = 0.0450, RMSE = 0.0650

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| bucket_size_mb_mean | 11.0 | -0.062789 |


### Sample 3: Resource `res-s3-2` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.190013
*   **Predicted Value:** 0.1272
*   **Reconstructed Prediction (sum):** 0.1272
*   **Evaluation Error Reference:** MAE = 0.0450, RMSE = 0.0650

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| bucket_size_mb_mean | 12.0 | -0.062789 |


---

## 3. Pipeline Context & Metadata
*   **Model Version:** 4.0.0
*   **Explainability Toolkit:** SHAP (TreeExplainer)
*   **Status:** Offline Explanation Pipeline Complete
