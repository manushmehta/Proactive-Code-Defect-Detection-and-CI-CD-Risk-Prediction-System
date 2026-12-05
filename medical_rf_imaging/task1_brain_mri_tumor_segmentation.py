"""
Task 1: Brain MRI Image Segmentation into Tumor and Non-Tumor Regions
Using Random Forest Classifier
========================================================================
- Extracts multi-scale visual & texture features per pixel
- Balances positive (tumor) and negative (healthy brain) pixel samples
- Trains Random Forest Classifier
- Evaluates with Dice Similarity Coefficient (DSC), IoU, Precision, Recall
- Saves visual segmentation comparisons and feature importance plots
"""

import os
import tempfile
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "mpl_cache")
import glob
from pathlib import Path
import numpy as np
import cv2
import matplotlib.pyplot as plt
from scipy import ndimage
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix, jaccard_score

# Paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "task1_tumor"
RESULTS_DIR = BASE_DIR / "results" / "task1"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def extract_pixel_features_mri(image: np.ndarray) -> np.ndarray:
    """
    Extracts an informative multi-scale feature vector for each pixel in a 2D MRI slice.
    Features:
      1. Normalized intensity
      2-4. Gaussian smoothed intensities at sigmas (1.0, 2.0, 4.0)
      5. Difference of Gaussians (DoG) (sigma 1 - sigma 4)
      6. Sobel Gradient Magnitude (Edges)
      7. Laplacian of Gaussian (LoG) (Blob/Tumor core detector)
      8. Local standard deviation / texture heterogeneity
      9. Normalized X coordinate
      10. Normalized Y coordinate
      11. Distance from brain center
    """
    h, w = image.shape
    norm_img = image.astype(np.float32) / 255.0

    features = []

    # 1. Raw Intensity
    features.append(norm_img.flatten())

    # 2-4. Multi-scale Gaussian Smoothing
    g1 = ndimage.gaussian_filter(norm_img, sigma=1.0)
    g2 = ndimage.gaussian_filter(norm_img, sigma=2.0)
    g4 = ndimage.gaussian_filter(norm_img, sigma=4.0)
    features.append(g1.flatten())
    features.append(g2.flatten())
    features.append(g4.flatten())

    # 5. Difference of Gaussians (DoG)
    dog = g1 - g4
    features.append(dog.flatten())

    # 6. Sobel Gradient Magnitude
    sobel_x = cv2.Sobel(norm_img, cv2.CV_32F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(norm_img, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(sobel_x**2 + sobel_y**2)
    features.append(grad_mag.flatten())

    # 7. Laplacian of Gaussian (LoG)
    log_feat = ndimage.gaussian_laplace(norm_img, sigma=2.0)
    features.append(log_feat.flatten())

    # 8. Local texture variation (variance filter)
    mean_local = cv2.blur(norm_img, (5, 5))
    sq_local = cv2.blur(norm_img**2, (5, 5))
    variance_local = np.maximum(0, sq_local - mean_local**2)
    std_local = np.sqrt(variance_local)
    features.append(std_local.flatten())

    # 9-11. Spatial coordinate features
    y_coords, x_coords = np.mgrid[0:h, 0:w]
    norm_x = (x_coords / float(w)).flatten()
    norm_y = (y_coords / float(h)).flatten()
    dist_center = np.sqrt((norm_x - 0.5)**2 + (norm_y - 0.5)**2)
    features.append(norm_x)
    features.append(norm_y)
    features.append(dist_center)

    feature_matrix = np.column_stack(features)
    return feature_matrix


FEATURE_NAMES = [
    "Raw_Intensity", "Gauss_s1", "Gauss_s2", "Gauss_s4", 
    "DoG_s1_s4", "Sobel_Grad_Mag", "Laplacian_of_Gauss", 
    "Local_Std_Texture", "Coord_X", "Coord_Y", "Dist_Center"
]


def load_dataset_samples(max_images: int = 15):
    """Loads MRI images and masks from dataset directory."""
    img_files = sorted(glob.glob(str(DATA_DIR / "images" / "*.png")))[:max_images]
    images, masks = [], []
    for f in img_files:
        filename = Path(f).name
        mask_path = DATA_DIR / "masks" / filename.replace(".png", "_mask.png")
        if not mask_path.exists():
            continue
        img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
        mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
        # Binarize mask (0: Non-tumor, 1: Tumor)
        mask = (mask > 127).astype(np.uint8)
        images.append(img)
        masks.append(mask)
    return images, masks


def build_training_matrix(images, masks, samples_per_image: int = 2500):
    """
    Extracts balanced pixel-level dataset across images.
    Addresses severe medical class imbalance (most pixels are non-tumor).
    """
    all_X = []
    all_y = []

    for img, mask in zip(images, masks):
        feat = extract_pixel_features_mri(img)
        labels = mask.flatten()

        pos_indices = np.where(labels == 1)[0]
        neg_indices = np.where(labels == 0)[0]

        # Balanced sampling
        n_pos = min(len(pos_indices), samples_per_image // 2)
        n_neg = samples_per_image - n_pos

        if n_pos > 0:
            selected_pos = np.random.choice(pos_indices, n_pos, replace=False)
        else:
            selected_pos = np.array([], dtype=int)

        selected_neg = np.random.choice(neg_indices, n_neg, replace=False)

        selected = np.concatenate([selected_pos, selected_neg])
        all_X.append(feat[selected])
        all_y.append(labels[selected])

    return np.vstack(all_X), np.concatenate(all_y)


def compute_dice_coefficient(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Computes Dice Similarity Coefficient (DSC)."""
    intersection = np.sum((y_true == 1) & (y_pred == 1))
    total = np.sum(y_true == 1) + np.sum(y_pred == 1)
    if total == 0:
        return 1.0 if np.sum(y_true) == 0 else 0.0
    return (2.0 * intersection) / float(total)


def run_tumor_segmentation_pipeline():
    print("\n=======================================================")
    print("TASK 1: Brain MRI Tumor Segmentation using Random Forest")
    print("=======================================================")

    images, masks = load_dataset_samples()
    print(f"Loaded {len(images)} MRI slices for training and evaluation.")

    # Train / Test split (80% train, 20% test)
    split_idx = int(0.8 * len(images))
    train_imgs, test_imgs = images[:split_idx], images[split_idx:]
    train_masks, test_masks = masks[:split_idx], masks[split_idx:]

    print(f"Training on {len(train_imgs)} images, Testing on {len(test_imgs)} images...")
    X_train, y_train = build_training_matrix(train_imgs, train_masks, samples_per_image=3000)
    print(f"Total training pixel feature matrix shape: {X_train.shape}")
    print(f"Class distribution - Tumor: {np.sum(y_train==1)}, Non-Tumor: {np.sum(y_train==0)}")

    # Initialize and train Random Forest Classifier
    rf_classifier = RandomForestClassifier(
        n_estimators=60,
        max_depth=14,
        min_samples_split=5,
        random_state=42,
        class_weight="balanced",
        n_jobs=2
    )
    print("Training Random Forest...")
    rf_classifier.fit(X_train, y_train)
    print("Training complete!")

    # Evaluate on test MRI images
    dice_scores = []
    iou_scores = []

    for idx, (img, true_mask) in enumerate(zip(test_imgs, test_masks)):
        feat = extract_pixel_features_mri(img)
        pred_flat = rf_classifier.predict(feat)
        pred_mask = pred_flat.reshape(img.shape)

        # Morphological post-processing (cleanup small noise specks)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        pred_cleaned = cv2.morphologyEx(pred_mask.astype(np.uint8), cv2.MORPH_OPEN, kernel)

        dice = compute_dice_coefficient(true_mask, pred_cleaned)
        iou = jaccard_score(true_mask.flatten(), pred_cleaned.flatten(), zero_division=1.0)
        dice_scores.append(dice)
        iou_scores.append(iou)

        print(f"Test Image {idx+1}: Dice = {dice:.4f}, IoU = {iou:.4f}")

        # Save Visual Comparison Plot
        fig, axes = plt.subplots(1, 4, figsize=(16, 4))
        axes[0].imshow(img, cmap="gray")
        axes[0].set_title("Input Brain MRI")
        axes[0].axis("off")

        axes[1].imshow(true_mask, cmap="hot")
        axes[1].set_title("Ground Truth Tumor")
        axes[1].axis("off")

        axes[2].imshow(pred_cleaned, cmap="hot")
        axes[2].set_title(f"RF Predicted Tumor\nDice: {dice:.3f}")
        axes[2].axis("off")

        # Color overlay on original MRI
        overlay = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
        overlay[pred_cleaned == 1] = [255, 30, 30]  # Red overlay for tumor
        axes[3].imshow(overlay)
        axes[3].set_title("Tumor Overlay")
        axes[3].axis("off")

        plt.tight_layout()
        plot_path = RESULTS_DIR / f"tumor_segmentation_result_{idx+1}.png"
        plt.savefig(plot_path, dpi=150)
        plt.close()

    print("\n----------------- Overall Results -----------------")
    print(f"Mean Dice Similarity Coefficient (DSC): {np.mean(dice_scores):.4f} +/- {np.std(dice_scores):.4f}")
    print(f"Mean Intersection over Union (IoU):     {np.mean(iou_scores):.4f} +/- {np.std(iou_scores):.4f}")

    # Plot Feature Importances
    importances = rf_classifier.feature_importances_
    plt.figure(figsize=(10, 5))
    indices = np.argsort(importances)[::-1]
    plt.bar(range(len(importances)), importances[indices], color="steelblue")
    plt.xticks(range(len(importances)), [FEATURE_NAMES[i] for i in indices], rotation=45, ha="right")
    plt.title("Random Forest Feature Importances for Brain Tumor Segmentation")
    plt.ylabel("Importance Score")
    plt.tight_layout()
    feat_plot = RESULTS_DIR / "feature_importance_tumor.png"
    plt.savefig(feat_plot, dpi=150)
    plt.close()
    print(f"Results and plots saved to: {RESULTS_DIR}")

    return {
        "mean_dice": float(np.mean(dice_scores)),
        "mean_iou": float(np.mean(iou_scores)),
        "model": rf_classifier
    }


if __name__ == "__main__":
    run_tumor_segmentation_pipeline()
