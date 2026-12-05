"""
Task 4: Multi-Class Segmentation of Brain MRI into Gray Matter (GM),
White Matter (WM), and Cerebrospinal Fluid (CSF) Using Random Forests
========================================================================
Performs 4-class anatomical brain tissue segmentation:
  - Class 0: Background / Non-brain
  - Class 1: Cerebrospinal Fluid (CSF)
  - Class 2: Gray Matter (GM)
  - Class 3: White Matter (WM)

Extracts:
  - Multi-scale intensity features (T1 relaxation contrast)
  - Anatomical spatial priors (radial distance, normalized coordinates)
  - Edge and gradient magnitude
  - Local neighbourhood variance

Evaluates:
  - Class-wise Dice Similarity Coefficients (DSC for CSF, GM, WM)
  - Macro-average Dice score & Mean IoU
  - Automated tissue volume calculation (fractional brain volume)
  - Color-coded multi-tissue visual segmentation overlay
"""

import os
import tempfile
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "mpl_cache")
import glob
from pathlib import Path
import numpy as np
import cv2
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from scipy import ndimage
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, jaccard_score

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "task4_multiclass_tissue"
RESULTS_DIR = BASE_DIR / "results" / "task4"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

CLASS_NAMES = ["Background", "CSF", "Gray Matter", "White Matter"]
# Colormap: Background (Black), CSF (Blue), Gray Matter (Green), White Matter (Yellow)
TISSUE_COLORS = ["#1a1a1a", "#1f77b4", "#2ca02c", "#ffbf00"]
TISSUE_CMAP = ListedColormap(TISSUE_COLORS)


def extract_multiclass_tissue_features(image: np.ndarray) -> np.ndarray:
    """
    Extracts multi-scale and spatial features per pixel for tissue discrimination.
    """
    h, w = image.shape
    norm_img = image.astype(np.float32) / 255.0

    features = []

    # 1. Intensity features
    features.append(norm_img.flatten())
    
    # Gaussian smoothings at multi-scale
    g1 = ndimage.gaussian_filter(norm_img, sigma=1.0)
    g2 = ndimage.gaussian_filter(norm_img, sigma=2.5)
    g4 = ndimage.gaussian_filter(norm_img, sigma=5.0)
    features.append(g1.flatten())
    features.append(g2.flatten())
    features.append(g4.flatten())

    # 2. Local contrast / variance (boundaries between GM, WM, CSF)
    mean_local = cv2.blur(norm_img, (5, 5))
    sq_local = cv2.blur(norm_img**2, (5, 5))
    var_local = np.maximum(0, sq_local - mean_local**2)
    features.append(np.sqrt(var_local).flatten())

    # 3. Gradient features (Sobel Magnitude & Laplacian)
    sx = cv2.Sobel(norm_img, cv2.CV_32F, 1, 0, ksize=3)
    sy = cv2.Sobel(norm_img, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(sx**2 + sy**2)
    laplacian = cv2.Laplacian(norm_img, cv2.CV_32F, ksize=3)
    features.append(grad_mag.flatten())
    features.append(laplacian.flatten())

    # 4. Anatomical Spatial Coordinates (Critical for differentiating deep vs cortex tissue)
    y_grid, x_grid = np.mgrid[0:h, 0:w]
    norm_x = (x_grid / float(w)).astype(np.float32).flatten()
    norm_y = (y_grid / float(h)).astype(np.float32).flatten()
    center_dist = np.sqrt((norm_x - 0.5)**2 + (norm_y - 0.5)**2)
    
    features.append(norm_x)
    features.append(norm_y)
    features.append(center_dist)

    return np.column_stack(features)


FEATURE_NAMES = [
    "Intensity_Raw", "Gauss_s1", "Gauss_s2.5", "Gauss_s5", 
    "Local_StdDev", "Gradient_Mag", "Laplacian", 
    "Norm_X", "Norm_Y", "Radial_Dist"
]


def load_dataset():
    img_files = sorted(glob.glob(str(DATA_DIR / "images" / "*.png")))
    images, masks = [], []
    for f in img_files:
        filename = Path(f).name
        label_file = DATA_DIR / "ground_truth" / filename.replace(".png", "_tissue.png")
        if label_file.exists():
            img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
            mask = cv2.imread(str(label_file), cv2.IMREAD_GRAYSCALE)
            images.append(img)
            masks.append(mask)
    return images, masks


def compute_classwise_dice(y_true: np.ndarray, y_pred: np.ndarray, num_classes: int = 4):
    """Computes Dice similarity coefficient for each tissue class."""
    dice_scores = {}
    for c in range(num_classes):
        true_c = (y_true == c)
        pred_c = (y_pred == c)
        intersection = np.sum(true_c & pred_c)
        total = np.sum(true_c) + np.sum(pred_c)
        if total == 0:
            dice_scores[c] = 1.0 if np.sum(true_c) == 0 else 0.0
        else:
            dice_scores[c] = (2.0 * intersection) / float(total)
    return dice_scores


def run_multiclass_tissue_segmentation():
    print("\n=======================================================================")
    print("TASK 4: Multi-Class Segmentation (GM, WM, CSF) using Random Forests")
    print("=======================================================================")

    images, masks = load_dataset()
    print(f"Loaded {len(images)} T1 MRI images with multi-tissue ground truth.")

    split_idx = int(0.7 * len(images))
    train_imgs, test_imgs = images[:split_idx], images[split_idx:]
    train_masks, test_masks = masks[:split_idx], masks[split_idx:]

    print(f"Training on {len(train_imgs)} scans, Testing on {len(test_imgs)} scans...")

    # Build stratified pixel training set
    X_train_list, y_train_list = [], []
    for img, mask in zip(train_imgs, train_masks):
        X_feat = extract_multiclass_tissue_features(img)
        labels = mask.flatten()

        for c in range(4):
            c_idx = np.where(labels == c)[0]
            n_select = min(len(c_idx), 1000)
            if n_select > 0:
                chosen = np.random.choice(c_idx, n_select, replace=False)
                X_train_list.append(X_feat[chosen])
                y_train_list.append(labels[chosen])

    X_train = np.vstack(X_train_list)
    y_train = np.concatenate(y_train_list)

    print(f"Total training pixel feature matrix: {X_train.shape}")
    print("Class distribution in training samples:")
    for c in range(4):
        print(f"  {CLASS_NAMES[c]}: {np.sum(y_train == c)} samples")

    # Train Multi-Class Random Forest
    rf_tissue = RandomForestClassifier(
        n_estimators=80,
        max_depth=16,
        min_samples_split=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=2
    )
    print("\nFitting Multi-Class Random Forest Classifier...")
    rf_tissue.fit(X_train, y_train)

    # Evaluate on Test Slices
    test_dices = {0: [], 1: [], 2: [], 3: []}
    
    for idx, (img, true_mask) in enumerate(zip(test_imgs, test_masks)):
        X_test = extract_multiclass_tissue_features(img)
        pred_flat = rf_tissue.predict(X_test)
        pred_mask = pred_flat.reshape(img.shape).astype(np.uint8)

        # Morphological post-processing per tissue
        # Light median filter removes high-frequency misclassifications
        pred_mask_clean = cv2.medianBlur(pred_mask, 3)

        dices = compute_classwise_dice(true_mask, pred_mask_clean, num_classes=4)
        for c in range(4):
            test_dices[c].append(dices[c])

        print(f"\nTest Image {idx+1} Results:")
        for c in range(1, 4):
            print(f"  {CLASS_NAMES[c]} Dice: {dices[c]:.4f}")

        # Compute Brain Tissue Volumes (Fractional tissue volumes)
        brain_pixels = np.sum(pred_mask_clean > 0)
        csf_vol = (np.sum(pred_mask_clean == 1) / brain_pixels) * 100
        gm_vol = (np.sum(pred_mask_clean == 2) / brain_pixels) * 100
        wm_vol = (np.sum(pred_mask_clean == 3) / brain_pixels) * 100
        print(f"  Volumetric Ratio -> CSF: {csf_vol:.1f}%, GM: {gm_vol:.1f}%, WM: {wm_vol:.1f}%")

        # Save Visual Comparison Plot
        fig, axes = plt.subplots(1, 3, figsize=(15, 5))
        axes[0].imshow(img, cmap="gray")
        axes[0].set_title("Input T1 MRI")
        axes[0].axis("off")

        im1 = axes[1].imshow(true_mask, cmap=TISSUE_CMAP, vmin=0, vmax=3)
        axes[1].set_title("Ground Truth (GM, WM, CSF)")
        axes[1].axis("off")

        im2 = axes[2].imshow(pred_mask_clean, cmap=TISSUE_CMAP, vmin=0, vmax=3)
        axes[2].set_title("RF Predicted Segmentation")
        axes[2].axis("off")

        # Create custom legend for tissues
        import matplotlib.patches as mpatches
        legend_patches = [
            mpatches.Patch(color=TISSUE_COLORS[0], label="Background"),
            mpatches.Patch(color=TISSUE_COLORS[1], label="CSF"),
            mpatches.Patch(color=TISSUE_COLORS[2], label="Gray Matter (GM)"),
            mpatches.Patch(color=TISSUE_COLORS[3], label="White Matter (WM)")
        ]
        fig.legend(handles=legend_patches, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.02))

        plt.tight_layout()
        plt.savefig(RESULTS_DIR / f"tissue_segmentation_case_{idx+1}.png", dpi=150, bbox_inches="tight")
        plt.close()

    print("\n----------------- Summary Quantitative Metrics -----------------")
    mean_dices = {}
    for c in range(1, 4):
        mean_d = float(np.mean(test_dices[c]))
        mean_dices[CLASS_NAMES[c]] = mean_d
        print(f"Mean Dice - {CLASS_NAMES[c]:<18}: {mean_d:.4f}")
    
    macro_dice = float(np.mean([mean_dices[CLASS_NAMES[c]] for c in range(1, 4)]))
    print(f"Macro Average Tissue Dice (CSF+GM+WM): {macro_dice:.4f}")

    # Plot Class-wise Dice Bar Chart
    plt.figure(figsize=(7, 4))
    classes = [CLASS_NAMES[c] for c in range(1, 4)]
    scores = [np.mean(test_dices[c]) for c in range(1, 4)]
    bar_colors = [TISSUE_COLORS[c] for c in range(1, 4)]
    bars = plt.bar(classes, scores, color=bar_colors, edgecolor="black")
    plt.ylim(0, 1.05)
    plt.ylabel("Dice Similarity Coefficient (DSC)")
    plt.title("Multi-Class Tissue Segmentation Performance")
    for bar in bars:
        h = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., h + 0.02, f"{h:.3f}", ha="center", va="bottom", fontweight="bold")
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "classwise_tissue_dice_scores.png", dpi=150)
    plt.close()

    # Feature Importance Plot
    importances = rf_tissue.feature_importances_
    sorted_idx = np.argsort(importances)[::-1]
    plt.figure(figsize=(10, 5))
    plt.bar(range(len(importances)), importances[sorted_idx], color="#6a3d9a")
    plt.xticks(range(len(importances)), [FEATURE_NAMES[i] for i in sorted_idx], rotation=45, ha="right")
    plt.ylabel("Gini Feature Importance")
    plt.title("Random Forest Feature Importance for Tissue Segmentation (GM, WM, CSF)")
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "tissue_feature_importance.png", dpi=150)
    plt.close()

    print(f"All tissue segmentation results and plots saved to: {RESULTS_DIR}")
    return {
        "mean_dices": mean_dices,
        "macro_dice": macro_dice,
        "model": rf_tissue
    }


if __name__ == "__main__":
    run_multiclass_tissue_segmentation()
