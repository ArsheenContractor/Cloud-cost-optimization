# Model Explainability Report - AWS S3 (UTILIZATION_PROFILE)

This report provides the global feature importances and sample local prediction breakdowns calculated using SHAP (SHapley Additive exPlanations) for the trained model.

---

## 1. Global Feature Importance (Test Split)

The following table lists the mean absolute SHAP value for each feature across all samples in the test split, sorted in descending order of impact.

| Feature Name | Mean Absolute SHAP Value |
| :--- | :--- |
| bucket_size_mb_mean | 0.087007 |
| region | 0.051069 |
| objects_count_mean | 0.000000 |

---

## 2. Local Prediction Breakdowns (Sample Walkthroughs)

This section traces sample test split predictions, displaying the SHAP baseline expected value, the final prediction, and the top features driving the output.

### Sample 1: Resource `res-s3-0` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.017323
*   **Predicted Class:** Inactive (Index 0)
*   **Classification Confidence Score:** 0.2334
*   **Reconstructed Margin Prediction (sum):** 0.0872

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| bucket_size_mb_mean | 10.0 | +0.069868 |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |


### Sample 2: Resource `res-s3-1` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.018955
*   **Predicted Class:** Low_Utility (Index 1)
*   **Classification Confidence Score:** 0.2267
*   **Reconstructed Margin Prediction (sum):** 0.1682

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| region | 1.0 | +0.109083 |
| bucket_size_mb_mean | 11.0 | +0.040158 |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |


### Sample 3: Resource `res-s3-2` (Window End: `2026-07-15T00:00:00+00:00`)

#### Prediction Summary
*   **SHAP Expected/Base Value:** 0.017323
*   **Predicted Class:** Inactive (Index 0)
*   **Classification Confidence Score:** 0.2334
*   **Reconstructed Margin Prediction (sum):** 0.0872

#### Top Positive Contributors (Drove Prediction Up)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |
| bucket_size_mb_mean | 12.0 | +0.069868 |

#### Top Negative Contributors (Pulled Prediction Down)
| Feature Name | Actual Value | SHAP Contribution |
| :--- | :--- | :--- |


---

## 3. Pipeline Context & Metadata
*   **Model Version:** 4.0.0
*   **Explainability Toolkit:** SHAP (TreeExplainer)
*   **Status:** Offline Explanation Pipeline Complete
