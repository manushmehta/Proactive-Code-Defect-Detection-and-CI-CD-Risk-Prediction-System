import json

print("=== PyDefect Defect Prediction Model Results ===")
with open("models/defect/pydefect_evaluation_results.json") as f:
    r = json.load(f)
print(f"Dataset: {r['dataset']}")
print(f"Train: {r['train_samples']} | Test: {r['test_samples']}")
print(f"Best model: {r['best_model']}")
for name, m in r["models"].items():
    print(f"  {name}: P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} AUC={m['roc_auc']:.3f}")

print("\n=== CI/CD Failure Prediction Model Results ===")
with open("models/cicd/evaluation_report.json") as f:
    r2 = json.load(f)
for m in r2:
    print(f"  {m['model_name']} ({m['dataset_name']}): P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} AUC={m['roc_auc']:.3f}")

with open("models/cicd/best_model_metadata.json") as f:
    bm = json.load(f)
print(f"Best CI/CD model: {bm['best_model_name']} | Train: {bm['total_records_trained']} | Test: {bm['total_records_tested']}")

print("\n=== Dataset Summary ===")
import pandas as pd
df = pd.read_csv("data/pydefectdata/pydefect_dataset.csv")
print(f"PyDefect: {len(df)} rows | Buggy rate: {df['buggy'].mean()*100:.1f}%")
print(f"  lint_errors: mean={df['lint_errors'].mean():.1f}, non-zero={( df['lint_errors']>0).sum()}/{len(df)}")
print(f"  security_warnings: mean={df['security_warnings'].mean():.1f}, non-zero={(df['security_warnings']>0).sum()}/{len(df)}")
print(f"  Projects: {df['project_name'].unique().tolist()}")

df2 = pd.read_csv("data/travistorrent/travistorrent_sample_synthetic.csv")
print(f"TravisTorrent: {len(df2)} rows | Failure rate: {(df2['tr_status']=='failed').mean()*100:.1f}%")
print(f"  Projects: {df2['gh_project_name'].unique().tolist()}")
