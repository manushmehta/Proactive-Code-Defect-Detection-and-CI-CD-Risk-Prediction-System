"""
Dataset Downloader & Synthesizer for Medical Imaging Tasks:
1. Brain MRI Tumor Segmentation (LGG / BraTS)
2. MRI Feature-Based Segmentation (Intensity, Gradient, Spatial Coordinates)
3. Diabetic Retinopathy Fundus Classification (APTOS / Messidor)
4. Multi-Class Brain Tissue Segmentation (CSF, GM, WM - BrainWeb / IBSR / OASIS)
"""

import os
import sys
import numpy as np
import cv2
import pandas as pd
from pathlib import Path

BASE_DATA_DIR = Path(__file__).resolve().parent / "data"

def ensure_dirs():
    dirs = [
        BASE_DATA_DIR / "task1_tumor",
        BASE_DATA_DIR / "task2_intensity_gradient",
        BASE_DATA_DIR / "task3_diabetic_retinopathy" / "images",
        BASE_DATA_DIR / "task4_multiclass_tissue"
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    return dirs


def download_kaggle_dataset(dataset_name: str, target_dir: Path):
    """
    Downloads dataset via kagglehub if installed and configured.
    Example dataset_name: 'mateuszbuda/lgg-mri-segmentation'
    """
    try:
        import kagglehub
        print(f"Downloading {dataset_name} using kagglehub...")
        path = kagglehub.dataset_download(dataset_name)
        print(f"Downloaded {dataset_name} to {path}")
        return path
    except Exception as e:
        print(f"Notice: kagglehub download failed or not logged in ({e}).")
        print("You can manually download the dataset or use synthetic/offline mode.")
        return None


def generate_synthetic_brain_tumor_data(num_samples: int = 15, img_size: int = 256):
    """
    Generates realistic 2D Brain MRI axial slices (T1-Gd/FLAIR appearance)
    with corresponding binary ground-truth tumor masks.
    """
    output_dir = BASE_DATA_DIR / "task1_tumor"
    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    masks_dir = output_dir / "masks"
    images_dir.mkdir(exist_ok=True)
    masks_dir.mkdir(exist_ok=True)

    np.random.seed(42)
    print(f"Generating {num_samples} synthetic Brain MRI slices with tumor masks...")

    for i in range(num_samples):
        # Base brain ellipse
        canvas = np.zeros((img_size, img_size), dtype=np.float32)
        center_x, center_y = img_size // 2, img_size // 2
        axes = (int(img_size * 0.38 + np.random.uniform(-5, 5)), 
                int(img_size * 0.44 + np.random.uniform(-5, 5)))
        
        cv2.ellipse(canvas, (center_x, center_y), axes, 0, 0, 360, 140, -1)
        
        # Add skull/scalp rim
        skull = np.zeros_like(canvas)
        cv2.ellipse(skull, (center_x, center_y), (axes[0] + 8, axes[1] + 8), 0, 0, 360, 200, 4)
        canvas = np.maximum(canvas, skull)
        
        # Ventricles (dark butterfly shape in center)
        cv2.ellipse(canvas, (center_x - 18, center_y), (8, 25), 15, 0, 360, 40, -1)
        cv2.ellipse(canvas, (center_x + 18, center_y), (8, 25), -15, 0, 360, 40, -1)

        # Gyri / Sulci texture noise
        noise = np.random.normal(0, 15, (img_size, img_size)).astype(np.float32)
        smoothed_noise = cv2.GaussianBlur(noise, (15, 15), 3)
        brain_mask = canvas > 50
        canvas[brain_mask] = canvas[brain_mask] + smoothed_noise[brain_mask]

        # Generate Tumor in one hemisphere
        has_tumor = (i % 5 != 0)  # 80% have tumor
        tumor_mask = np.zeros((img_size, img_size), dtype=np.uint8)

        if has_tumor:
            tx = int(center_x + np.random.choice([-1, 1]) * np.random.uniform(30, 60))
            ty = int(center_y + np.random.uniform(-40, 40))
            tradius_x = int(np.random.uniform(14, 28))
            tradius_y = int(np.random.uniform(12, 24))
            angle = np.random.uniform(0, 180)

            # Hyperintense core & edema ring (FLAIR hyperintensity)
            cv2.ellipse(tumor_mask, (tx, ty), (tradius_x, tradius_y), angle, 0, 360, 1, -1)
            # Add irregular border
            irregularity = np.random.normal(0, 3, (img_size, img_size))
            irregularity = cv2.GaussianBlur(irregularity, (7, 7), 2)
            
            # Boost tumor intensity on image
            canvas[tumor_mask == 1] = np.clip(canvas[tumor_mask == 1] + 85 + irregularity[tumor_mask == 1] * 5, 0, 255)

        # Normalize and save
        canvas = np.clip(canvas, 0, 255).astype(np.uint8)
        
        cv2.imwrite(str(images_dir / f"mri_slice_{i:03d}.png"), canvas)
        cv2.imwrite(str(masks_dir / f"mri_slice_{i:03d}_mask.png"), tumor_mask * 255)

    print(f"Brain MRI tumor dataset ready at: {output_dir}")
    return output_dir


def generate_synthetic_diabetic_retinopathy_data(num_samples: int = 40, img_size: int = 256):
    """
    Generates synthetic retinal fundus images with labels:
    0: Normal
    1: Mild DR (microaneurysms)
    2: Moderate / Severe DR (exudates, hemorrhages, cotton wool spots)
    """
    output_dir = BASE_DATA_DIR / "task3_diabetic_retinopathy"
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    np.random.seed(101)
    metadata = []
    print(f"Generating {num_samples} synthetic Fundus images for Diabetic Retinopathy...")

    for i in range(num_samples):
        # Determine class: 0 (Normal), 1 (Mild DR), 2 (Severe DR)
        label = i % 3

        # Fundus circular background (orange/red-orange retina)
        fundus = np.zeros((img_size, img_size, 3), dtype=np.float32)
        center = (img_size // 2, img_size // 2)
        radius = int(img_size * 0.46)

        # Base retinal color (R high, G medium, B low)
        base_color = np.array([25, 80, 210], dtype=np.float32)  # BGR order
        cv2.circle(fundus, center, radius, base_color.tolist(), -1)

        # Optic Disc (yellowish bright oval)
        od_center = (center[0] - int(radius * 0.5), center[1])
        cv2.circle(fundus, od_center, int(radius * 0.18), (120, 215, 250), -1)

        # Macula / Fovea (dark reddish area on opposite side)
        macula_center = (center[0] + int(radius * 0.25), center[1])
        cv2.circle(fundus, macula_center, int(radius * 0.15), (20, 50, 160), -1)

        # Blood vessels branching outward from Optic Disc (dark branching lines)
        for angle in np.linspace(-np.pi/2, np.pi/2, 6):
            pt1 = od_center
            for step in range(1, 6):
                pt2 = (int(pt1[0] + np.cos(angle) * 25 + np.random.normal(0, 3)),
                       int(pt1[1] + np.sin(angle) * 25 + np.random.normal(0, 3)))
                thickness = max(1, 3 - step // 2)
                cv2.line(fundus, pt1, pt2, (15, 35, 120), thickness)
                pt1 = pt2

        # Add lesions based on Diabetic Retinopathy severity
        if label == 1:
            # Mild DR: Small red dots (Microaneurysms)
            for _ in range(np.random.randint(5, 12)):
                lx = int(np.random.uniform(center[0] - radius * 0.6, center[0] + radius * 0.6))
                ly = int(np.random.uniform(center[1] - radius * 0.6, center[1] + radius * 0.6))
                cv2.circle(fundus, (lx, ly), np.random.randint(1, 3), (10, 20, 90), -1)

        elif label == 2:
            # Severe DR: Multiple microaneurysms + Bright Yellow Hard Exudates + Hemorrhages
            for _ in range(np.random.randint(15, 30)):
                lx = int(np.random.uniform(center[0] - radius * 0.6, center[0] + radius * 0.6))
                ly = int(np.random.uniform(center[1] - radius * 0.6, center[1] + radius * 0.6))
                cv2.circle(fundus, (lx, ly), np.random.randint(1, 4), (10, 20, 80), -1)
            
            # Hard exudates (yellow/white flecks)
            for _ in range(np.random.randint(8, 16)):
                ex = int(np.random.uniform(center[0] - radius * 0.4, center[0] + radius * 0.4))
                ey = int(np.random.uniform(center[1] - radius * 0.4, center[1] + radius * 0.4))
                cv2.circle(fundus, (ex, ey), np.random.randint(2, 5), (160, 240, 255), -1)

        # Smooth and add subtle sensor noise
        fundus = cv2.GaussianBlur(fundus, (3, 3), 0.8)
        noise = np.random.normal(0, 4, fundus.shape).astype(np.float32)
        fundus = np.clip(fundus + noise, 0, 255).astype(np.uint8)

        filename = f"fundus_{i:04d}.png"
        cv2.imwrite(str(images_dir / filename), fundus)
        metadata.append({"image_id": filename, "diagnosis": label, 
                         "diagnosis_name": ["No_DR", "Mild_DR", "Severe_DR"][label]})

    df = pd.DataFrame(metadata)
    df.to_csv(output_dir / "labels.csv", index=False)
    print(f"Diabetic retinopathy dataset ready at: {output_dir}")
    return output_dir


def generate_synthetic_multiclass_mri_tissue_data(num_samples: int = 10, img_size: int = 256):
    """
    Generates T1-weighted brain MRI axial slices with 4 ground truth classes:
    0: Background (Air / Skull bone)
    1: Cerebrospinal Fluid (CSF) - low intensity on T1
    2: Gray Matter (GM) - intermediate intensity on T1
    3: White Matter (WM) - high intensity on T1
    """
    output_dir = BASE_DATA_DIR / "task4_multiclass_tissue"
    images_dir = output_dir / "images"
    labels_dir = output_dir / "ground_truth"
    images_dir.mkdir(parents=True, exist_ok=True)
    labels_dir.mkdir(parents=True, exist_ok=True)

    np.random.seed(2024)
    print(f"Generating {num_samples} T1 MRI slices with 4-class tissue segmentation masks...")

    for i in range(num_samples):
        image = np.zeros((img_size, img_size), dtype=np.float32)
        label_mask = np.zeros((img_size, img_size), dtype=np.uint8)
        center = (img_size // 2, img_size // 2)

        # Head contour (Background vs Tissue)
        outer_axes = (int(img_size * 0.38), int(img_size * 0.44))
        
        # 1. Gray Matter outer layer (Cerebral Cortex)
        cv2.ellipse(label_mask, center, outer_axes, 0, 0, 360, 2, -1)

        # 2. White Matter inner core
        inner_axes = (int(img_size * 0.28), int(img_size * 0.33))
        cv2.ellipse(label_mask, center, inner_axes, 0, 0, 360, 3, -1)

        # 3. CSF spaces: Ventricles in deep center & outer subarachnoid space
        # Ventricles:
        cv2.ellipse(label_mask, (center[0] - 18, center[1]), (9, 28), 15, 0, 360, 1, -1)
        cv2.ellipse(label_mask, (center[0] + 18, center[1]), (9, 28), -15, 0, 360, 1, -1)
        # Third ventricle:
        cv2.ellipse(label_mask, center, (4, 18), 0, 0, 360, 1, -1)

        # Outer CSF rim
        csf_rim = np.zeros((img_size, img_size), dtype=np.uint8)
        cv2.ellipse(csf_rim, center, (outer_axes[0] + 3, outer_axes[1] + 3), 0, 0, 360, 1, 3)
        label_mask[csf_rim == 1] = 1

        # Synthesize T1 MRI intensity profile based on realistic tissue properties:
        # CSF: ~45 (dark)
        # GM:  ~130 (intermediate)
        # WM:  ~195 (bright)
        # Background: ~10
        image[label_mask == 0] = np.random.normal(8, 3, np.sum(label_mask == 0))
        image[label_mask == 1] = np.random.normal(50, 8, np.sum(label_mask == 1))
        image[label_mask == 2] = np.random.normal(135, 12, np.sum(label_mask == 2))
        image[label_mask == 3] = np.random.normal(198, 14, np.sum(label_mask == 3))

        # Add skull bone & scalp
        skull_mask = np.zeros((img_size, img_size), dtype=np.uint8)
        cv2.ellipse(skull_mask, center, (outer_axes[0] + 9, outer_axes[1] + 9), 0, 0, 360, 1, 4)
        image[skull_mask == 1] = 160
        # Background remains 0 in ground truth mask

        # Spatial bias field simulation (common MRI B1 inhomogeneity artifact)
        x = np.linspace(-1, 1, img_size)
        y = np.linspace(-1, 1, img_size)
        xx, yy = np.meshgrid(x, y)
        bias_field = 1.0 + 0.15 * xx - 0.10 * (yy ** 2)
        image = image * bias_field

        image = np.clip(image, 0, 255).astype(np.uint8)

        cv2.imwrite(str(images_dir / f"mri_t1_{i:03d}.png"), image)
        cv2.imwrite(str(labels_dir / f"mri_t1_{i:03d}_tissue.png"), label_mask)

    print(f"Multi-class MRI tissue dataset ready at: {output_dir}")
    return output_dir


def prepare_all_datasets():
    print("=" * 60)
    print("Preparing Datasets for all 4 Medical Random Forest Tasks...")
    print("=" * 60)
    ensure_dirs()
    generate_synthetic_brain_tumor_data(num_samples=15)
    generate_synthetic_diabetic_retinopathy_data(num_samples=40)
    generate_synthetic_multiclass_mri_tissue_data(num_samples=10)
    print("\nAll datasets initialized and ready in: ", BASE_DATA_DIR)


if __name__ == "__main__":
    prepare_all_datasets()
