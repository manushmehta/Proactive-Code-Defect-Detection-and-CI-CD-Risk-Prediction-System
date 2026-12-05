# Medical Image Analysis with Random Forest Classifiers

Complete, self-contained implementation of four machine learning medical image processing tasks using **Random Forest**:

1. **Brain MRI Image Segmentation into Tumor and Non-Tumor Regions**
2. **Random Forest-Based Segmentation of MRI Images Using Pixel Intensity, Gradient, and Spatial Coordinates**
3. **Random Forest-Based Classification of Diabetic Retinopathy Images Using Extracted Image Features**
4. **Multi-Class Segmentation of MRI Images into Gray Matter (GM), White Matter (WM), and Cerebrospinal Fluid (CSF)**

---

## 📁 Project Structure

```
medical_rf_imaging/
│
├── main.py                                           # Master runner for all tasks
├── dataset_downloader.py                             # Automatic dataset setup & high-fidelity phantom generator
├── download_real_datasets.py                         # Downloader & links for Kaggle/BrainWeb benchmark datasets
├── requirements.txt                                  # Dependency requirements
│
├── task1_brain_mri_tumor_segmentation.py             # Task 1: Brain Tumor Segmentation
├── task2_mri_segmentation_intensity_gradient_coords.py # Task 2: Intensity, Gradient & Spatial Segmentation
├── task3_diabetic_retinopathy_classification.py      # Task 3: Diabetic Retinopathy Feature Classification
├── task4_mri_multiclass_gm_wm_csf.py                 # Task 4: Multi-Class Brain Tissue (GM, WM, CSF)
│
├── data/                                             # Dataset directory
│   ├── task1_tumor/                                  # MRI images & binary tumor masks
│   ├── task3_diabetic_retinopathy/                   # Retinal fundus images & labels.csv
│   └── task4_multiclass_tissue/                      # T1 MRI slices & 4-class ground truth
│
└── results/                                          # Generated outputs, visual comparisons & plots
    ├── task1/                                        # Tumor segmentation overlays & feature importance
    ├── task2/                                        # Feature breakdown plots (Intensity vs Gradient vs Spatial)
    ├── task3/                                        # Extracted features CSV, confusion matrix, ROC plots
    └── task4/                                        # Color-coded tissue maps & class-wise Dice bar charts
```

---

## 🚀 How to Run

### 1. Install Requirements
```bash
pip install -r requirements.txt
```

### 2. Run All 4 Tasks End-to-End
```bash
python main.py --task all
```

### 3. Run Any Individual Task
```bash
# Task 1: Brain Tumor Segmentation
python main.py --task 1

# Task 2: Intensity, Gradient, and Spatial Coordinates Segmentation
python main.py --task 2

# Task 3: Diabetic Retinopathy Classification
python main.py --task 3

# Task 4: Multi-Class GM, WM, CSF Tissue Segmentation
python main.py --task 4
```

---

## 🌐 Real-World Benchmark Datasets

The repository includes both an **automatic data generator** (which creates realistic medical images for immediate testing without any logins) and full support for downloading real-world clinical benchmarks:

| Task | Benchmark Dataset | Source / Download Link | CLI Download Command |
|---|---|---|---|
| **Task 1 & 2** | **LGG MRI Segmentation (TCGA-LGG)** | [Kaggle Dataset](https://www.kaggle.com/datasets/mateuszbuda/lgg-mri-segmentation) | `kaggle datasets download -d mateuszbuda/lgg-mri-segmentation` |
| **Task 3** | **APTOS 2019 Blindness Detection** | [Kaggle APTOS 2019](https://www.kaggle.com/c/aptos2019-blindness-detection) | `kaggle competitions download -c aptos2019-blindness-detection` |
| **Task 3 (Alternative)** | **Messidor Retinal Fundus** | [Messidor Dataset](https://www.adcis.net/en/third-party/messidor/) | Direct Download via ADCIS |
| **Task 4** | **BrainWeb Simulated Brain Database** | [BrainWeb McGill](https://brainweb.bic.mni.mcgill.ca/brainweb/) | Web interface download for 20 anatomical volumes |
| **Task 4 (Alternative)** | **IBSR 18 (Internet Brain Segmentation Repository)** | [NITRC IBSR](https://www.nitrc.org/projects/ibsr) | Direct NITRC download |

---

## 🔬 Implementation Details by Task

### Task 1: Brain Tumor Segmentation
- **Per-pixel Feature Engineering**:
  - Raw normalized intensity
  - Multi-scale Gaussian smoothing ($\sigma = 1.0, 2.0, 4.0$)
  - Difference of Gaussians (DoG) for edge and blob identification
  - Sobel gradient magnitude
  - Laplacian of Gaussian (LoG)
  - Local standard deviation / texture heterogeneity
  - Spatial coordinates and radial distance from the center
- **Class Balancing**: Balanced stratified sampling of tumor vs healthy brain pixels to resolve class imbalance.
- **Evaluation**: Dice Similarity Coefficient (DSC) and Jaccard Index (IoU).

### Task 2: Segmentation with Intensity, Gradient & Spatial Coordinates
- **Explicit Feature Categorization**:
  1. **Pixel Intensity**: Raw intensity, local mean blur, local difference ($I - \mu$), local min/max, dynamic range.
  2. **Gradient**: Horizontal Sobel $G_x$, Vertical Sobel $G_y$, Gradient Magnitude $|G|$, Gradient Orientation $\theta$, Laplacian $\nabla^2 I$.
  3. **Spatial Coordinates**: Normalized $X$ coordinate, Normalized $Y$ coordinate, Euclidean distance from anatomical center $R = \sqrt{(X-0.5)^2 + (Y-0.5)^2}$, Polar angle $\phi$.
- **Visualization**: Feature importance breakdown comparing Intensity vs Gradient vs Spatial contributions.

### Task 3: Diabetic Retinopathy Classification
- **Extracted Clinical Image Features**:
  1. **Color Space Moments**: Green channel mean, std, skewness, kurtosis, and red-to-green ratio.
  2. **Microaneurysms & Hemorrhages**: Morphological Bottom-Hat transformation + CLAHE enhancement.
  3. **Hard Exudates**: Morphological Top-Hat filtering to isolate bright intra-retinal lipid deposits.
  4. **Texture & Spatial Structure**: Gray-Level Co-occurrence Matrix (GLCM) extracting Contrast, Dissimilarity, Homogeneity, Energy, and Correlation.
  5. **Vascular Irregularities**: Multi-orientation Gabor filter bank responses.
  6. **Entropy**: Shannon entropy of green channel.
- **Model**: Multi-class Random Forest with Stratified Cross-Validation and Confusion Matrix visualization.

### Task 4: Multi-Class Segmentation (GM, WM, CSF)
- **4 Classes**: Background (0), CSF (1), Gray Matter (2), White Matter (3).
- **Features**: T1 relaxation intensity differences, multi-scale neighborhood Gaussian filters, anatomical spatial coordinates (reflecting that white matter is centralized while gray matter is peripheral cortex and CSF occupies ventricles).
- **Outputs**:
  - Class-wise Dice score for each tissue type.
  - Volumetric tissue ratios (Fractional volume of CSF, GM, WM).
  - Color-coded multi-tissue segmentation maps.
