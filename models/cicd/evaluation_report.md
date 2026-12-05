# CI/CD Build Failure Prediction - Model Evaluation Report

| Model | Dataset | Total | Failures | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | Specificity |
|---|---|---|---|---|---|---|---|---|---|
| **LogisticRegression** | Real TravisTorrent Python | 300567 | 74645 | 0.947 | 0.948 | 0.947 | 0.973 | 0.950 | 0.983 |
| **RandomForest** | Real TravisTorrent Python | 300567 | 74645 | 0.948 | 0.947 | 0.948 | 0.976 | 0.957 | 0.983 |
| **GradientBoosting** | Real TravisTorrent Python | 300567 | 74645 | 0.948 | 0.944 | 0.946 | 0.977 | 0.960 | 0.983 |
