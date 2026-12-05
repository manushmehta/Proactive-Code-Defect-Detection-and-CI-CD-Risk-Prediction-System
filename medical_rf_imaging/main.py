"""
Master Runner for Medical Imaging Random Forest Pipeline
=======================================================
Usage:
  python main.py --all           # Runs dataset setup and all 4 tasks
  python main.py --task 1        # Runs Task 1: Brain Tumor Segmentation
  python main.py --task 2        # Runs Task 2: Intensity, Gradient & Spatial Segmentation
  python main.py --task 3        # Runs Task 3: Diabetic Retinopathy Classification
  python main.py --task 4        # Runs Task 4: Multi-Class GM, WM, CSF Segmentation
"""

import sys
import argparse
from pathlib import Path

# Add directory to sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

from dataset_downloader import prepare_all_datasets
from task1_brain_mri_tumor_segmentation import run_tumor_segmentation_pipeline
from task2_mri_segmentation_intensity_gradient_coords import run_feature_based_segmentation
from task3_diabetic_retinopathy_classification import run_diabetic_retinopathy_pipeline
from task4_mri_multiclass_gm_wm_csf import run_multiclass_tissue_segmentation

def main():
    parser = argparse.ArgumentParser(description="Medical Imaging Random Forest Pipeline")
    parser.add_argument("--task", type=str, default="all",
                        choices=["1", "2", "3", "4", "all", "prep"],
                        help="Specify which task to execute (1, 2, 3, 4, prep, or all)")
    args = parser.parse_args()

    print("\n" + "=" * 70)
    print("  MEDICAL IMAGE ANALYSIS USING RANDOM FOREST CLASSIFIERS")
    print("=" * 70)

    # Ensure datasets are ready
    if args.task == "prep" or not (BASE_DIR / "data" / "task1_tumor" / "images").exists():
        prepare_all_datasets()
        if args.task == "prep":
            return

    if args.task in ["1", "all"]:
        run_tumor_segmentation_pipeline()

    if args.task in ["2", "all"]:
        run_feature_based_segmentation()

    if args.task in ["3", "all"]:
        run_diabetic_retinopathy_pipeline()

    if args.task in ["4", "all"]:
        run_multiclass_tissue_segmentation()

    print("\n" + "=" * 70)
    print(f"All requested tasks executed successfully!")
    print(f"Results and visual figures are stored in: {BASE_DIR / 'results'}")
    print("=" * 70)

if __name__ == "__main__":
    main()
