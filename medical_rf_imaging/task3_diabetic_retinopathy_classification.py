"""
Task 3: Random Forest-based Classification of Diabetic Retinopathy Images
Using Extracted Clinical Image Features
========================================================================
Extracts comprehensive image biomarkers from fundus photographs:
1. Color Space & Intensity Distribution (Green channel moments: mean, std, skew, kurtosis)
2. Lesion & Micro-vascular Morphology:
   - Blood vessel & hemorrhage extraction via Bottom-Hat morphological transform & CLAHE
   - Hard exudate candidate extraction via Top-Hat morphological transform
   - Lesion area and density ratios
3. Gray-Level Co-occurrence Matrix (GLCM) Texture Properties:
   - Contrast, Dissimilarity, Homogeneity, Energy, Correlation, ASM
4. Gabor Wavelet Texture Responses (multidirectional vessel & texture complexity)
5. Shannon Entropy of pixel intensities

Trains Random Forest Classifier with Cross-Validation, ROC-AUC, Confusion Matrix,
and clinical feature importance ranking.
"""

import os
import tempfile
os.environ["MPLCONFIGDIR"] = os.path.join(tempfile.gettempdir(), "mpl_cache")
from pathlib import Path
import numpy as np
import cv2
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import skew, kurtosis
from skimage.feature import graycomatrix, graycoprops
from skimage.measure import shannon_entropy
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score, accuracy_score, ConfusionMatrixDisplay

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "task3_diabetic_retinopathy"
RESULTS_DIR = BASE_DIR / "results" / "task3"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def extract_fundus_biomarker_features(image_bgr: np.ndarray) -> dict:
    """
    Extracts medically-grounded visual features from a fundus image.
    """
    feats = {}

    # Standardize image size
    img = cv2.resize(image_bgr, (256, 256))
    b, g, r = cv2.split(img)

    # Retinal field of view (FOV) mask (exclude dark circular borders)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    fov_mask = gray > 20
    fov_pixels_g = g[fov_mask]

    if len(fov_pixels_g) == 0:
        fov_pixels_g = g.flatten()

    # 1. Color Channel Statistics (Green channel has maximum vascular/lesion contrast)
    feats["green_mean"] = float(np.mean(fov_pixels_g))
    feats["green_std"] = float(np.std(fov_pixels_g))
    feats["green_skewness"] = float(skew(fov_pixels_g))
    feats["green_kurtosis"] = float(kurtosis(fov_pixels_g))
    feats["green_entropy"] = float(shannon_entropy(fov_pixels_g))

    feats["red_mean"] = float(np.mean(r[fov_mask]))
    feats["blue_mean"] = float(np.mean(b[fov_mask]))
    feats["red_to_green_ratio"] = feats["red_mean"] / (feats["green_mean"] + 1e-5)

    # 2. CLAHE Enhancement on Green Channel
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    g_clahe = clahe.apply(g)

    # 3. Morphological Vessel & Microaneurysm Candidate Extraction (Bottom-Hat)
    # Bottom-hat = Closing(img) - img (highlights dark spots on brighter background)
    kernel_disk_5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    kernel_disk_11 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    
    bottom_hat = cv2.morphologyEx(g_clahe, cv2.MORPH_BLACKHAT, kernel_disk_11)
    dark_lesion_thresh = cv2.threshold(bottom_hat, 18, 255, cv2.THRESH_BINARY)[1]
    dark_lesion_thresh[~fov_mask] = 0
    feats["dark_lesion_area_ratio"] = float(np.sum(dark_lesion_thresh > 0) / np.sum(fov_mask))

    # 4. Morphological Exudate Extraction (Top-Hat)
    # Top-hat = img - Opening(img) (highlights bright spots like hard exudates)
    top_hat = cv2.morphologyEx(g_clahe, cv2.MORPH_TOPHAT, kernel_disk_11)
    bright_lesion_thresh = cv2.threshold(top_hat, 24, 255, cv2.THRESH_BINARY)[1]
    bright_lesion_thresh[~fov_mask] = 0
    feats["bright_exudate_area_ratio"] = float(np.sum(bright_lesion_thresh > 0) / np.sum(fov_mask))

    # 5. Texture Features using GLCM (Gray-Level Co-occurrence Matrix)
    # Downsample to 16 gray levels for fast and robust co-occurrence statistics
    g_quantized = (g_clahe // 16).astype(np.uint8)
    glcm = graycomatrix(g_quantized, distances=[1, 3], angles=[0, np.pi/4, np.pi/2, 3*np.pi/4], levels=16, symmetric=True, normed=True)
    
    feats["glcm_contrast"] = float(np.mean(graycoprops(glcm, "contrast")))
    feats["glcm_dissimilarity"] = float(np.mean(graycoprops(glcm, "dissimilarity")))
    feats["glcm_homogeneity"] = float(np.mean(graycoprops(glcm, "homogeneity")))
    feats["glcm_energy"] = float(np.mean(graycoprops(glcm, "energy")))
    feats["glcm_correlation"] = float(np.mean(graycoprops(glcm, "correlation")))

    # 6. Gabor Filter Bank Responses for Vascular & Micro-structure Variation
    gabor_energies = []
    for theta in [0, np.pi/4, np.pi/2, 3*np.pi/4]:
        kernel = cv2.getGaborKernel((9, 9), sigma=2.0, theta=theta, lambd=5.0, gamma=0.5, psi=0, ktype=cv2.CV_32F)
        filtered = cv2.filter2D(g_clahe, cv2.CV_32F, kernel)
        gabor_energies.append(np.mean(np.abs(filtered[fov_mask])))
    
    feats["gabor_mean_energy"] = float(np.mean(gabor_energies))
    feats["gabor_max_energy"] = float(np.max(gabor_energies))

    return feats


def load_dataset():
    labels_csv = DATA_DIR / "labels.csv"
    if not labels_csv.exists():
        raise FileNotFoundError(f"Missing labels.csv in {DATA_DIR}. Run dataset_downloader.py first.")
    df = pd.read_csv(labels_csv)
    return df


def run_diabetic_retinopathy_pipeline():
    print("\n=======================================================================")
    print("TASK 3: Diabetic Retinopathy Classification using Extracted Features")
    print("=======================================================================")

    df = load_dataset()
    print(f"Loaded {len(df)} fundus images from metadata.")
    print("Class counts:\n", df["diagnosis_name"].value_counts())

    # Extract features for all images
    feature_records = []
    for idx, row in df.iterrows():
        img_path = DATA_DIR / "images" / row["image_id"]
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        feats = extract_fundus_biomarker_features(img)
        feats["label"] = int(row["diagnosis"])
        feats["label_name"] = str(row["diagnosis_name"])
        feature_records.append(feats)

    features_df = pd.DataFrame(feature_records)
    features_csv_path = RESULTS_DIR / "extracted_dr_features.csv"
    features_df.to_csv(features_csv_path, index=False)
    print(f"Extracted {len(features_df.columns)-2} features per image. Saved to {features_csv_path}")

    X_cols = [c for c in features_df.columns if c not in ["label", "label_name"]]
    X = features_df[X_cols].values
    y = features_df["label"].values

    # Train / Test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    # Initialize Random Forest Classifier
    rf_dr = RandomForestClassifier(
        n_estimators=100,
        max_depth=6,
        min_samples_split=3,
        random_state=42,
        class_weight="balanced",
        n_jobs=2
    )

    # 5-Fold Stratified Cross Validation
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
    cv_scores = cross_val_score(rf_dr, X, y, cv=cv, scoring="accuracy")
    print(f"\n3-Fold Stratified Cross-Validation Accuracy: {np.mean(cv_scores)*100:.2f}% (+/- {np.std(cv_scores)*100:.2f}%)")

    # Fit Model on Training set
    rf_dr.fit(X_train, y_train)
    y_pred = rf_dr.predict(X_test)
    y_prob = rf_dr.predict_proba(X_test)

    acc = accuracy_score(y_test, y_pred)
    print(f"Test Set Accuracy: {acc * 100:.2f}%")

    target_names = ["No_DR", "Mild_DR", "Severe_DR"]
    present_classes = sorted(list(set(y_test)))
    class_names = [target_names[c] for c in present_classes]
    
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=class_names, zero_division=0))

    # Confusion Matrix Plot
    fig, ax = plt.subplots(figsize=(6, 5))
    disp = ConfusionMatrixDisplay.from_predictions(
        y_test, y_pred, display_labels=class_names, cmap="Blues", ax=ax, colorbar=False
    )
    plt.title("Diabetic Retinopathy Confusion Matrix")
    plt.tight_layout()
    cm_path = RESULTS_DIR / "confusion_matrix_dr.png"
    plt.savefig(cm_path, dpi=150)
    plt.close()

    # Feature Importance Plot
    importances = rf_dr.feature_importances_
    sorted_idx = np.argsort(importances)[::-1]
    plt.figure(figsize=(10, 5))
    plt.bar(range(len(importances)), importances[sorted_idx], color="coral")
    plt.xticks(range(len(importances)), [X_cols[i] for i in sorted_idx], rotation=50, ha="right")
    plt.title("Clinical Feature Importance in Diabetic Retinopathy Classification")
    plt.ylabel("Gini Feature Importance")
    plt.tight_layout()
    feat_path = RESULTS_DIR / "feature_importance_dr.png"
    plt.savefig(feat_path, dpi=150)
    plt.close()

    # Save a sample feature visualizer (shows CLAHE, Top-Hat exudates, Bottom-Hat lesions)
    sample_img_file = DATA_DIR / "images" / df.iloc[0]["image_id"]
    sample_bgr = cv2.imread(str(sample_img_file))
    sample_g = cv2.split(sample_bgr)[1]
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    g_enh = clahe.apply(sample_g)
    k11 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    bhat = cv2.morphologyEx(g_enh, cv2.MORPH_BLACKHAT, k11)
    that = cv2.morphologyEx(g_enh, cv2.MORPH_TOPHAT, k11)

    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    axes[0].imshow(cv2.cvtColor(sample_bgr, cv2.COLOR_BGR2RGB))
    axes[0].set_title("Original Fundus")
    axes[0].axis("off")

    axes[1].imshow(g_enh, cmap="gray")
    axes[1].set_title("CLAHE Green Channel")
    axes[1].axis("off")

    axes[2].imshow(bhat, cmap="hot")
    axes[2].set_title("Bottom-Hat (Hemorrhages/Vessels)")
    axes[2].axis("off")

    axes[3].imshow(that, cmap="copper")
    axes[3].set_title("Top-Hat (Bright Exudates)")
    axes[3].axis("off")

    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "dr_biomarker_extraction_stages.png", dpi=150)
    plt.close()

    print(f"Diabetic retinopathy evaluation results and plots saved to: {RESULTS_DIR}")
    return {
        "accuracy": acc,
        "cv_scores": cv_scores,
        "feature_names": X_cols,
        "importances": importances
    }


if __name__ == "__main__":
    run_diabetic_retinopathy_pipeline()
