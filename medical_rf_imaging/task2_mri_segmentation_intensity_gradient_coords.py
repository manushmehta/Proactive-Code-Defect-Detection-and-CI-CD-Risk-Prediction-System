"""
Task 2: Random Forest-based Segmentation of MRI Images Using
Pixel Intensity, Gradient, and Spatial Coordinates
========================================================================
Explicitly implements:
1. Pixel Intensity Features (raw intensity, local mean, intensity difference, min/max)
2. Gradient Features (Sobel X, Sobel Y, gradient magnitude, orientation, Laplacian)
3. Spatial Coordinates (normalized X, normalized Y, radial distance from center, polar angle)

Trains a Random Forest pixel classifier, visualizes feature importance for each category,
and demonstrates segmentation on brain MRI.
"""

import os
import tempfile
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "mpl_cache")
import glob
from pathlib import Path
import numpy as np
import cv2
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, jaccard_score

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "task1_tumor"
RESULTS_DIR = BASE_DIR / "results" / "task2"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def extract_intensity_gradient_spatial_features(image: np.ndarray):
    """
    Constructs a feature representation for every pixel:
    - Group A: Pixel Intensity
    - Group B: Gradient Features
    - Group C: Spatial Coordinates
    """
    h, w = image.shape
    norm_img = image.astype(np.float32) / 255.0

    features = {}

    # ---------------- 1. PIXEL INTENSITY FEATURES ----------------
    features["Intensity_Raw"] = norm_img.flatten()
    local_mean = cv2.blur(norm_img, (5, 5))
    features["Intensity_LocalMean"] = local_mean.flatten()
    features["Intensity_DiffLocal"] = (norm_img - local_mean).flatten()

    kernel_3x3 = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    local_min = cv2.erode(norm_img, kernel_3x3)
    local_max = cv2.dilate(norm_img, kernel_3x3)
    features["Intensity_LocalMin"] = local_min.flatten()
    features["Intensity_LocalMax"] = local_max.flatten()
    features["Intensity_DynamicRange"] = (local_max - local_min).flatten()

    # ---------------- 2. GRADIENT FEATURES ----------------
    sobel_x = cv2.Sobel(norm_img, cv2.CV_32F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(norm_img, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(sobel_x**2 + sobel_y**2)
    grad_dir = np.arctan2(sobel_y, sobel_x + 1e-7)
    laplacian = cv2.Laplacian(norm_img, cv2.CV_32F, ksize=3)

    features["Gradient_SobelX"] = sobel_x.flatten()
    features["Gradient_SobelY"] = sobel_y.flatten()
    features["Gradient_Magnitude"] = grad_mag.flatten()
    features["Gradient_Orientation"] = grad_dir.flatten()
    features["Gradient_Laplacian"] = laplacian.flatten()

    # ---------------- 3. SPATIAL COORDINATE FEATURES ----------------
    y_grid, x_grid = np.mgrid[0:h, 0:w]
    norm_x = (x_grid / float(w)).astype(np.float32)
    norm_y = (y_grid / float(h)).astype(np.float32)
    
    # Radial distance from anatomical center
    center_dist = np.sqrt((norm_x - 0.5)**2 + (norm_y - 0.5)**2)
    polar_angle = np.arctan2(norm_y - 0.5, norm_x - 0.5)

    features["Spatial_CoordX"] = norm_x.flatten()
    features["Spatial_CoordY"] = norm_y.flatten()
    features["Spatial_CenterDist"] = center_dist.flatten()
    features["Spatial_PolarAngle"] = polar_angle.flatten()

    feature_names = list(features.keys())
    feature_matrix = np.column_stack([features[k] for k in feature_names])
    return feature_matrix, feature_names


def load_dataset():
    """Loads available MRI slices and segmentation ground truth."""
    img_files = sorted(glob.glob(str(DATA_DIR / "images" / "*.png")))
    images, masks = [], []
    for f in img_files:
        filename = Path(f).name
        mask_path = DATA_DIR / "masks" / filename.replace(".png", "_mask.png")
        if mask_path.exists():
            img = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
            mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
            images.append(img)
            masks.append((mask > 127).astype(np.uint8))
    return images, masks


def run_feature_based_segmentation():
    print("\n=======================================================================")
    print("TASK 2: MRI Segmentation using Pixel Intensity, Gradient & Spatial Coordinates")
    print("=======================================================================")

    images, masks = load_dataset()
    print(f"Loaded {len(images)} images for feature extraction and segmentation.")

    split_idx = int(0.75 * len(images))
    train_imgs, test_imgs = images[:split_idx], images[split_idx:]
    train_masks, test_masks = masks[:split_idx], masks[split_idx:]

    print("Extracting Intensity, Gradient, and Spatial Coordinate features...")
    # Sample balanced points for training
    X_train_list, y_train_list = [], []
    feat_names = None

    for img, mask in zip(train_imgs, train_masks):
        X_feat, feat_names = extract_intensity_gradient_spatial_features(img)
        labels = mask.flatten()

        pos_idx = np.where(labels == 1)[0]
        neg_idx = np.where(labels == 0)[0]

        n_pos = min(len(pos_idx), 1500)
        n_neg = 1500

        pos_chosen = np.random.choice(pos_idx, n_pos, replace=False) if len(pos_idx) > 0 else np.array([], dtype=int)
        neg_chosen = np.random.choice(neg_idx, n_neg, replace=False)

        chosen = np.concatenate([pos_chosen, neg_chosen])
        X_train_list.append(X_feat[chosen])
        y_train_list.append(labels[chosen])

    X_train = np.vstack(X_train_list)
    y_train = np.concatenate(y_train_list)

    print(f"Feature Matrix size: {X_train.shape[0]} samples x {X_train.shape[1]} features")
    print(f"Feature categories extracted: {len(feat_names)} total features")

    # Fit Random Forest
    rf = RandomForestClassifier(
        n_estimators=70,
        max_depth=15,
        min_samples_split=4,
        class_weight="balanced",
        random_state=42,
        n_jobs=2
    )
    print("Fitting Random Forest classifier...")
    rf.fit(X_train, y_train)

    # Test and Evaluate
    all_y_true, all_y_pred = [], []
    test_dices = []

    for idx, (img, mask) in enumerate(zip(test_imgs, test_masks)):
        X_test, _ = extract_intensity_gradient_spatial_features(img)
        pred_labels = rf.predict(X_test)
        pred_map = pred_labels.reshape(img.shape)

        # Cleanup
        pred_map = cv2.medianBlur(pred_map.astype(np.uint8), 3)

        intersection = np.sum((mask == 1) & (pred_map == 1))
        dice = (2.0 * intersection) / (np.sum(mask == 1) + np.sum(pred_map == 1) + 1e-7)
        test_dices.append(dice)

        all_y_true.extend(mask.flatten())
        all_y_pred.extend(pred_map.flatten())

        # Visualization
        fig, axes = plt.subplots(1, 4, figsize=(16, 4))
        axes[0].imshow(img, cmap="gray")
        axes[0].set_title("Input MRI Slice")
        axes[0].axis("off")

        # Feature map preview (Gradient magnitude)
        _, fnames = extract_intensity_gradient_spatial_features(img)
        grad_idx = fnames.index("Gradient_Magnitude")
        axes[1].imshow(X_test[:, grad_idx].reshape(img.shape), cmap="viridis")
        axes[1].set_title("Sobel Gradient Magnitude")
        axes[1].axis("off")

        axes[2].imshow(mask, cmap="gray")
        axes[2].set_title("Ground Truth Mask")
        axes[2].axis("off")

        axes[3].imshow(pred_map, cmap="plasma")
        axes[3].set_title(f"RF Segmentation (Dice: {dice:.3f})")
        axes[3].axis("off")

        plt.tight_layout()
        plt.savefig(RESULTS_DIR / f"test_segmentation_case_{idx+1}.png", dpi=150)
        plt.close()

    acc = accuracy_score(all_y_true, all_y_pred)
    prec, rec, f1, _ = precision_recall_fscore_support(all_y_true, all_y_pred, average="binary", zero_division=1.0)
    iou = jaccard_score(all_y_true, all_y_pred, zero_division=1.0)

    print("\n----------------- Quantitative Evaluation -----------------")
    print(f"Overall Pixel Accuracy:     {acc * 100:.2f}%")
    print(f"Precision:                  {prec:.4f}")
    print(f"Recall:                     {rec:.4f}")
    print(f"F1 / Dice Score:            {np.mean(test_dices):.4f}")
    print(f"Intersection over Union:    {iou:.4f}")

    # Plot Grouped Feature Importances (Intensity vs Gradient vs Spatial)
    importances = rf.feature_importances_
    plt.figure(figsize=(12, 6))
    
    # Assign color by category
    colors = []
    for name in feat_names:
        if name.startswith("Intensity"):
            colors.append("#2b5c8f")  # Blue
        elif name.startswith("Gradient"):
            colors.append("#d95f02")  # Orange
        else:
            colors.append("#2ca02c")  # Green

    sorted_idx = np.argsort(importances)[::-1]
    bars = plt.bar(range(len(importances)), importances[sorted_idx], color=[colors[i] for i in sorted_idx])
    plt.xticks(range(len(importances)), [feat_names[i] for i in sorted_idx], rotation=50, ha="right")
    plt.ylabel("Relative Feature Importance")
    plt.title("Random Forest Feature Importance: Intensity (Blue) vs Gradient (Orange) vs Spatial (Green)")
    
    # Custom legend
    import matplotlib.patches as mpatches
    p_int = mpatches.Patch(color='#2b5c8f', label='Intensity Features')
    p_grad = mpatches.Patch(color='#d95f02', label='Gradient Features')
    p_spat = mpatches.Patch(color='#2ca02c', label='Spatial Coordinates')
    plt.legend(handles=[p_int, p_grad, p_spat])
    
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "feature_importance_breakdown.png", dpi=150)
    plt.close()

    print(f"Feature importance breakdown plot saved to {RESULTS_DIR}")
    return {
        "accuracy": acc,
        "mean_dice": float(np.mean(test_dices)),
        "feature_names": feat_names,
        "importances": importances
    }


if __name__ == "__main__":
    run_feature_based_segmentation()
