"""
Real-World Dataset Downloader & Direct Dataset Links
===================================================
This script provides direct download options for standard benchmark datasets:
1. LGG Brain MRI Segmentation (Task 1 & Task 2)
   - Source: Kaggle (Mateusz Buda et al.)
   - Dataset ID: 'mateuszbuda/lgg-mri-segmentation'
   - Direct Web Link: https://www.kaggle.com/datasets/mateuszbuda/lgg-mri-segmentation

2. APTOS 2019 Blindness Detection / Messidor (Task 3)
   - Source: Kaggle / APTOS
   - Dataset ID: 'mariaherrerot/aptos2019-blindness-detection' or 'c/aptos2019-blindness-detection'
   - Direct Web Link: https://www.kaggle.com/c/aptos2019-blindness-detection

3. BrainWeb / IBSR 18 Multi-Class Brain Tissue (Task 4)
   - Source: McGill McConnell Brain Imaging Centre (BrainWeb) / NITRC IBSR
   - Direct Web Link: https://brainweb.bic.mni.mcgill.ca/brainweb/
   - IBSR: https://www.nitrc.org/projects/ibsr
"""

import sys
import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def download_kaggle_dataset(dataset_slug: str, target_subfolder: str):
    print(f"\nAttempting to download '{dataset_slug}' using kagglehub...")
    try:
        import kagglehub
        downloaded_path = kagglehub.dataset_download(dataset_slug)
        print(f"Downloaded successfully to cache: {downloaded_path}")
        dest = BASE_DIR / "data" / target_subfolder / "raw_download"
        dest.mkdir(parents=True, exist_ok=True)
        print(f"Dataset files available at: {downloaded_path}")
        return downloaded_path
    except Exception as e:
        print(f"Kagglehub download notice: {e}")
        print("\nTo download manually using Kaggle CLI or Web:")
        print(f"  1. Go to https://www.kaggle.com/datasets/{dataset_slug}")
        print(f"  2. Or run: kaggle datasets download -d {dataset_slug}")
        return None

if __name__ == "__main__":
    print("=" * 70)
    print("Benchmark Datasets Guide and Automated Fetcher")
    print("=" * 70)
    print("Options:")
    print("1. Download LGG Brain MRI Tumor Dataset (Kaggle)")
    print("2. Download APTOS 2019 Diabetic Retinopathy Dataset (Kaggle)")
    print("3. Print direct web links and instructions for all 4 tasks")
    print("=" * 70)

    # Attempt download of LGG MRI
    download_kaggle_dataset("mateuszbuda/lgg-mri-segmentation", "task1_tumor")
