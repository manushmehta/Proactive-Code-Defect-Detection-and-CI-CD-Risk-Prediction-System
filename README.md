# Proactive Code Defect Detection & CI/CD Risk Prediction System

**Department of Information Technology, National Institute of Technology, Kurukshetra**

A full-stack, research-oriented software intelligence platform that analyzes **Python repositories**, detects static quality and security issues, predicts software defect risk and CI/CD build-failure probability, explains predictions using **SHAP** attributions, generates **SHAP-informed AI code fixes**, and integrates directly with **GitHub Pull Requests** (via both a One-Click Patch Committer and a native GitHub Actions PR Risk Bot).

> **Important:** This system serves as a decision-support tool. It does **not** guarantee bug-free software or prevent every CI/CD failure. All ML outputs are statistical estimates, not proofs of defects.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Features by Module](#features-by-module)
3. [Prerequisites](#prerequisites)
4. [Installation](#installation)
5. [Running the Application](#running-the-application)
6. [Cloud Deployment (Vercel + Render + MongoDB Atlas)](#cloud-deployment-vercel--render--mongodb-atlas)
7. [CLI Usage](#cli-usage)
8. [GitHub Actions PR Risk Bot & One-Click Patch Committer](#github-actions-pr-risk-bot--one-click-patch-committer)
9. [API Documentation](#api-documentation)
10. [ML Model Training & Evaluation](#ml-model-training--evaluation)
11. [Testing](#testing)
12. [Project Structure](#project-structure)
13. [Datasets](#datasets)
14. [Environment Variables](#environment-variables)
15. [Evaluation Results](#evaluation-results)
16. [Known Limitations](#known-limitations)

---

## Architecture Overview

```
┌──────────────────┐     ┌──────────────────┐     ┌────────────┐
│  React Frontend  │◄───►│ FastAPI Backend  │◄───►│  MongoDB   │
│ (Vite+Tailwind)  │     │   (REST API)     │     │            │
└────────┬─────────┘     └────────┬─────────┘     └────────────┘
         │                        │
         │         ┌──────────────┼──────────────┐
         │         ▼              ▼              ▼
         │  ┌───────────┐  ┌──────────────┐  ┌──────────────┐
         │  │ Analyzer  │  │  Defect ML   │  │  CI/CD ML    │
         │  │ (Part 1)  │  │ (PyDefect)   │  │(TravisTorrent│
         │  └─────┬─────┘  └──────┬───────┘  └──────┬───────┘
         │        │               │                 │
         │        └───────────────┼─────────────────┘
         │                        ▼
         │        ┌───────────────────────────────┐
         │        │ Explainability & LLM Auto-Fix │
         │        │ (SHAP + Recommendations + AI) │
         │        └───────────────┬───────────────┘
         │                        │
         └────────────────────────▼──────────────────────────┐
                                  ▼                          │
                  ┌───────────────────────────────┐          │
                  │   GitHub DevSecOps Integration│◄─────────┘
                  │ • One-Click Patch Committer   │
                  │ • GitHub Actions PR Risk Bot  │
                  └───────────────────────────────┘
```

---

## Features by Module

### Part 1 — Static Code Analysis Engine (`analyzer/`)
- **AST Analysis**: Python source parsing, function/class/import extraction, structural metrics
- **Ruff Linting**: Code quality issue detection with rule categorization
- **Mypy Type Checking**: Static type error detection with error codes
- **Bandit Security Scanning**: Security vulnerability pattern detection with severity classification
- **Radon Code Metrics**: LOC, LLOC, SLOC, comments, blank lines, cyclomatic complexity, maintainability index, Halstead volume/difficulty/effort
- **Git Change Analysis**: Revision comparison, file change tracking, source and test code churn
- **CLI Interface**: `python -m analyzer.cli --project <path>`
- **JSON Reporting**: Structured reports with per-tool execution status

### Part 2 — ML-Based Software Defect Prediction (`ml/defect_prediction/`)
- **PyDefectData Dataset**: Mined Python commit-level dataset (**10,379 samples** across **Flask**, **Requests**, and **Click**)
- **24 Engineered Features**: 18 base static/complexity/lint/churn metrics plus 6 auto-derived density and churn features (`churn`, `churn_ratio`, `complexity_density`, `lint_density`, `effort_per_line`, `security_density`) computed transparently in `PyDefectPreprocessor`
- **Models**: Random Forest (selected best model), HistGradientBoosting / Gradient Boosting, Logistic Regression
- **Feature Extraction**: Maps Part 1 analyzer output directly to the inference schema (auto-deriving the 6 density features from the 18 base inputs)

### Part 3 — ML-Based CI/CD Failure Prediction (`ml/cicd_prediction/`)
- **TravisTorrent Dataset**: Trained on **1,502,831 real Python builds** (`1,202,264` train / `300,567` test)
- **Leakage-Safe Feature Engineering**: Strictly excludes post-execution build/test logs (`tr_log_*`), keeping only pre-execution git, diff, and historical CI indicators (`prev_build_failed`, `recent_failure_count`, `consecutive_failures`, churn, SLOC, PR flags)
- **Strict Temporal Split**: Chronological train/test splitting to prevent future data leakage
- **Models**: Random Forest (selected best model), Logistic Regression, Gradient Boosting, XGBoost

### Part 4 — Explainability, SHAP-Informed LLM Auto-Fix & Recommendations (`explainability/`)
- **SHAP Explanations**: Local and global feature importance for tree and linear models, with built-in model feature-importance fallback
- **SHAP-Informed LLM Auto-Fix (`explainability/llm_autofix.py`)**: Embeds top SHAP feature attributions and predicted risk probabilities directly into the LLM prompt so generated patches target statistical risk drivers alongside static findings. Supports:
  - Google Gemini REST/SDK (`gemini-flash-lite-latest`, `gemini-3.5-flash-lite`, `gemini-flash-latest`, and fallback tiers)
  - OpenRouter (`mistralai/mistral-7b-instruct`)
  - OpenAI (`gpt-4o-mini`)
- **Actionable Recommendations**: Evidence-based suggestions synthesized across static analysis, defect ML, and CI/CD ML
- **Risk Classification**: Maps predicted probabilities into `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL` tiers

### Part 5 — Full-Stack Web Application & GitHub Automation (`backend/`, `frontend/`, `github_action/`)
- **Authentication**: JWT + bcrypt with HTTP-only cookie support
- **Project Submission**: Public Git URL cloning or local ZIP archive upload with Python file validation
- **Windows Git Clone Resilience**: Robust workspace cleanup (`_safe_rmtree` handling read-only `.git` objects) and `git show` blob-level checkout recovery if a repository contains paths invalid on Windows
- **Real-Time Analysis Dashboard & Reports**: Live status polling, module badges, findings table, SHAP visualizations, and paginated analysis history
- **One-Click Patch Committer** (`backend/services/github_push.py`, `frontend/src/components/PatchCommitter.jsx`):
  - Sanitizes local temporary/OS paths to clean repository-relative paths
  - Fetches ground-truth file contents from the base branch (`main`) and performs line-targeted patching (`apply_patch_to_file`) preserving surrounding lines and indentation
  - Creates or resets the fix branch, commits the patched file, and opens a Pull Request via the GitHub REST API
- **GitHub Actions Webhook PR Bot** (`github_action/`, `.github/workflows/pr-risk-bot.yml`):
  - Runs automatically on Python PR events (`opened`, `synchronize`, `reopened`)
  - Computes defect/CI risk and renders Unicode SHAP attribution bars directly in PR comment threads (updating existing bot comments cleanly)
  - Exposes `POST /api/analysis/webhooks/github` for server-side GitHub webhook handling

### Part 6 — Testing & Evaluation (`tests/`)
- Unit, integration, schema, explainability, static analyzer, defect prediction, and CI/CD prediction tests (`pytest tests/ -v`)

---

## Prerequisites

- **Python 3.10+** (3.12 verified)
- **Node.js 18+** and **npm**
- **MongoDB** running locally on `localhost:27017`
- **Git** installed and available in `PATH`

---

## Installation

### 1. Set up Python environment

```powershell
cd "e:\Final Year Project"
python -m venv venv
venv\Scripts\activate     # Windows
pip install -r requirements.txt
```

### 2. Configure environment

```powershell
copy .env.example .env
# Edit .env with your MongoDB URL, JWT_SECRET_KEY, and optional LLM / GitHub keys
```

### 3. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

### 4. Start MongoDB

Ensure MongoDB is running on `localhost:27017` (default).

---

## Running the Application

### Start the Backend (Terminal 1)

```powershell
cd "e:\Final Year Project"
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

- API Base: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Start the Frontend (Terminal 2)

```powershell
cd "e:\Final Year Project\frontend"
npm run dev
```

- Web App: `http://localhost:5173`

### User Workflow

1. Visit `http://localhost:5173` and Sign Up / Log In.
2. Click **New Analysis**.
3. Enter a project name and either a Git repository URL (for example, `https://github.com/pallets/click.git`, `https://github.com/psf/requests.git`, or `https://github.com/pallets/flask.git`) or upload a `.zip` archive.
4. Choose **Full Analysis** or **Compare Revisions** and click **Start Analysis**.
5. Inspect findings, ML defect/CI risk gauges, and SHAP feature attributions in the report.
6. Click **AI Fix** on any finding to generate a SHAP-informed fix, then expand **One-Click Patch Committer** to open a GitHub Pull Request directly from the report UI.

---

## Cloud Deployment (Vercel + Render + MongoDB Atlas)

The repository is pre-configured for split cloud deployment:

1. **MongoDB Atlas (Database)**: Create a free cluster, copy the `mongodb+srv://...` connection string, and allow network access (`0.0.0.0/0`).
2. **GitHub Push**: Push the project to GitHub (`models/**/*.joblib` are tracked at ~29.7 MB total, while large CSV datasets stay ignored).
3. **Render (Backend API)**:
   - Connect your GitHub repo using [`render.yaml`](render.yaml) / [`Dockerfile`](Dockerfile) (`Python 3.12`, `git`, and health check at `/api/health`).
   - Set environment variables: `MONGODB_URL`, `ALLOWED_ORIGINS` (your Vercel URL), and optional `GEMINI_API_KEY` / `OPENROUTER_API_KEY`.
4. **Vercel (Frontend)**:
   - Import the repo in Vercel with **Root Directory** set to `frontend`.
   - Framework preset: **Vite** (`npm run build`, output `dist`, SPA rewrites in `frontend/vercel.json`).
   - Set `VITE_API_URL` to your Render backend URL (e.g. `https://defectguard-api.onrender.com`).

---

## CLI Usage

### Full Project Analysis

```powershell
python -m analyzer.cli --project sample_project
```

### Revision Comparison

```powershell
python -m analyzer.cli --project sample_project --base HEAD~1 --head HEAD
```

### Save Report / Summary Format

```powershell
python -m analyzer.cli --project sample_project --output report.json
python -m analyzer.cli --project sample_project --format summary
```

---

## GitHub Actions PR Risk Bot & One-Click Patch Committer

### 1. PR Risk Bot (`.github/workflows/pr-risk-bot.yml` & `github_action/action.yml`)
When added to a repository, `.github/workflows/pr-risk-bot.yml` triggers on `pull_request` changes touching `**.py` files and runs `./github_action`:

- **`inputs.github-token`**: Token used to post/update PR comments (defaults to `${{ github.token }}`)
- **`inputs.fail-on-risk`**: Optional gate threshold (`'critical'`, `'high'`, or `'never'`)
- **`inputs.enable-shap-bars`**: Renders Unicode SHAP attribution bars in the PR card (`"true"`)
- **`inputs.enable-autofix`**: Includes AI-suggested remediation details (`"true"`)
- **Outputs**: `defect-probability`, `cicd-failure-probability`, `risk-level`

### 2. One-Click Patch Committer
From any AI Fix card in the web UI:
1. Enter `owner/repo` (auto-detected if analyzed from a GitHub URL) and a GitHub Personal Access Token (`repo` scope).
2. Review the sanitized repository-relative target file path, base branch, fix branch, and PR title.
3. Click **Submit Pull Request** — the backend fetches the file's ground-truth content from the base branch, patches only the flagged line(s) with matched indentation, pushes the fix branch, and returns the live Pull Request link.

---

## API Documentation

### System
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Application metadata |
| GET | `/api/health` | Health check |

### Authentication (`/api/auth`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/signup` | Register new user |
| POST | `/api/auth/login` | Login and obtain JWT token |
| POST | `/api/auth/logout` | Logout (clear cookie) |
| GET | `/api/auth/me` | Get current user profile |
| GET | `/api/auth/verify` | Verify token validity |

### Projects (`/api/projects`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/projects/` | Create new project |
| GET | `/api/projects/` | List user's projects |
| GET | `/api/projects/{project_id}` | Get project details |
| POST | `/api/projects/upload-zip` | Upload ZIP project |

### Analysis, Auto-Fix & GitHub (`/api/analysis`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/analysis/start` | Start analysis run |
| GET | `/api/analysis/status/{run_id}` | Poll analysis run status |
| GET | `/api/analysis/report/{run_id}` | Get full analysis report |
| GET | `/api/analysis/history` | Get paginated analysis history |
| POST | `/api/analysis/autofix` | Generate SHAP-informed LLM fix for a finding |
| GET | `/api/analysis/llm-status` | Check configured LLM provider availability |
| POST | `/api/analysis/github-push` | Patch file, create branch, and open GitHub PR |
| POST | `/api/analysis/webhooks/github` | Handle GitHub Webhook PR events |

---

## ML Model Training & Evaluation

### Defect Prediction (`PyDefectData` — 10,379 rows, 24 features)

```powershell
# Expand dataset & retrain with CV + chronological evaluation
python data/expand_and_boost_pydefect.py

# Standard training / evaluation CLI
python -m ml.defect_prediction.train --dataset pydefect
python -m ml.defect_prediction.evaluate
```

### CI/CD Failure Prediction (`TravisTorrent` — 1,502,831 Python builds)

```powershell
# Retrain on real TravisTorrent Python subset
python data/train_on_real_travistorrent.py

# Standard training / evaluation CLI
python -m ml.cicd_prediction.train
python -m ml.cicd_prediction.evaluate
```

Model artifacts and evaluation reports are stored under `models/defect/` and `models/cicd/`.

---

## Testing

```powershell
# Run full test suite
pytest tests/ -v

# Run individual test suites
pytest tests/test_analyzer/ -v
pytest tests/test_defect_prediction.py -v
pytest tests/test_ml/test_cicd_prediction.py -v
pytest tests/test_explainability/ -v
pytest tests/test_backend/ -v
pytest tests/test_integration/ -v
```

### Frontend Production Build Verification

```powershell
cd frontend
npm run build
```

---

## Project Structure

```
e:\Final Year Project\
├── .github/workflows/
│   └── pr-risk-bot.yml              # GitHub Actions PR workflow
├── analyzer/                        # Part 1: Static Analysis Engine
│   ├── ast_analyzer.py              # Python AST parsing
│   ├── ruff_analyzer.py             # Ruff linting
│   ├── mypy_analyzer.py             # Mypy type checking
│   ├── bandit_analyzer.py           # Bandit security scanning
│   ├── metrics.py                   # Radon + AST code metrics
│   ├── git_analyzer.py              # Git diff & churn analysis
│   ├── report.py                    # Report aggregation
│   └── cli.py                       # CLI interface
├── ml/                              # Parts 2 & 3: ML Pipelines
│   ├── common/utils.py              # Shared ML utilities
│   ├── defect_prediction/           # PyDefectData pipeline (24 features)
│   └── cicd_prediction/             # TravisTorrent CI/CD pipeline
├── explainability/                  # Part 4: Explainability & AI Auto-Fix
│   ├── schemas.py                   # Structured output schemas
│   ├── shap_explainer.py            # SHAP attribution engine
│   ├── recommendations.py           # Actionable recommendation engine
│   └── llm_autofix.py               # SHAP-informed LLM fix generator
├── backend/                         # Part 5: FastAPI Backend
│   ├── main.py                      # Application entry point & CORS
│   ├── config.py                    # Pydantic settings (.env)
│   ├── auth/auth.py                 # JWT + bcrypt auth
│   ├── routes/
│   │   ├── auth_routes.py
│   │   ├── project_routes.py
│   │   └── analysis_routes.py       # Analysis, autofix, github-push, webhooks
│   ├── models/                      # MongoDB async access & schemas
│   ├── schemas/api_schemas.py       # Request/response Pydantic models
│   └── services/
│       ├── analysis_service.py      # Pipeline orchestrator & Windows clone recovery
│       └── github_push.py           # Line-targeted GitHub PR committer
├── frontend/                        # Part 5: React Frontend (Vite + Tailwind)
│   └── src/
│       ├── api/client.js            # Axios API client
│       ├── components/
│       │   └── PatchCommitter.jsx   # One-Click Patch Committer UI
│       └── pages/                   # Dashboard, New Analysis, Report, History
├── github_action/                   # GitHub Action PR Risk Bot
│   ├── action.yml
│   └── pr_risk_bot.py
├── data/                            # Datasets & mining/training scripts
│   ├── pydefectdata/pydefect_dataset.csv
│   ├── travistorrent/
│   ├── expand_and_boost_pydefect.py
│   └── train_on_real_travistorrent.py
├── models/                          # Trained .joblib artifacts & evaluation JSONs
│   ├── defect/
│   └── cicd/
├── tests/                           # Part 6: Pytest suites
├── sample_project/                  # Sample Python project for CLI/UI tests
├── requirements.txt
├── pyproject.toml
├── .env.example
└── README.md
```

---

## Datasets

### PyDefectData (`data/pydefectdata/pydefect_dataset.csv`)
- **Source Repositories Mined**: `pallets/flask` (4,226), `psf/requests` (3,228), `pallets/click` (2,925)
- **Size**: **10,379 commits** (`8,884` clean / `1,495` buggy; 14.4% buggy rate)
- **Label**: `buggy` (`0` / `1`)
- **Language**: Python
- **Features (24 total)**:
  - **18 Base Metrics**: `loc`, `lloc`, `sloc`, `comments`, `blank`, `cyclomatic_complexity`, `max_cyclomatic_complexity`, `maintainability_index`, `halstead_volume`, `halstead_difficulty`, `halstead_effort`, `num_functions`, `num_classes`, `lint_errors`, `security_warnings`, `type_errors`, `lines_added`, `lines_deleted`
  - **6 Derived Density & Churn Metrics**: `churn`, `churn_ratio`, `complexity_density`, `lint_density`, `effort_per_line`, `security_density`

### TravisTorrent (`data/travistorrent/`)
- **Source**: [Figshare](https://figshare.com/articles/dataset/TravisTorrent/19314170) / [TravisTorrent Data Format](https://testroots.github.io/travistorrent-site/page_dataformat/)
- **Size**: **1,502,831 Python builds** (26.0% failure rate), split chronologically into `1,202,264` training and `300,567` test records
- **Label**: `tr_status` mapped to binary build failure (`0` / `1`)
- **Features**: Strictly pre-execution git, churn, repository, and historical CI streak features (leakage-free)

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MONGODB_URL` | `mongodb://localhost:27017` | MongoDB connection string |
| `MONGODB_DB_NAME` | `defect_detection` | Database name |
| `JWT_SECRET_KEY` | `dev-secret-...` | JWT signing secret (change in production) |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `JWT_EXPIRATION_MINUTES` | `1440` | Token expiration (minutes) |
| `APP_ENV` | `development` | Environment mode |
| `APP_PORT` | `8000` | Backend HTTP port |
| `MAX_REPO_SIZE_MB` | `500` | Maximum repository size for cloning |
| `ANALYSIS_TIMEOUT_SECONDS` | `600` | Subprocess/analysis timeout |
| `GEMINI_API_KEY` | `""` | Google Gemini API key for AI Auto-Fix |
| `OPENROUTER_API_KEY` | `""` | OpenRouter API key fallback for AI Auto-Fix |
| `OPENAI_API_KEY` | `""` | OpenAI API key fallback for AI Auto-Fix |
| `GITHUB_TOKEN` | `""` | Optional default GitHub PAT (`repo` scope) |
| `VITE_API_URL` | `http://localhost:8000/api` | Frontend API base URL |

---

## Evaluation Results

### Defect Prediction (`PyDefectData` — 10,379 Samples, 24 Features)

#### Stratified 5-Fold Cross-Validation (Benchmark)
| Model | Accuracy | Precision | Recall | F1-Score | ROC-AUC |
|-------|----------|-----------|--------|----------|---------|
| **Random Forest** ⭐ | 72.66% | 24.69% | 43.88% | **0.3158** | **0.6827** |
| HistGradientBoosting | **73.44%** | 24.22% | 39.53% | 0.3002 | 0.6676 |
| Logistic Regression | 56.97% | 19.58% | **63.95%** | 0.2998 | 0.6339 |

#### Chronological Out-of-Time Split (Deployment Realism)
| Model | Accuracy | ROC-AUC | Calibrated Threshold | Calibrated Recall | Calibrated F1 |
|-------|----------|---------|----------------------|-------------------|---------------|
| **Random Forest** ⭐ | 68.11% | **0.5687** | 0.22 | 88.50% | **0.3585** |
| Gradient Boosting | **79.24%** | 0.5556 | 0.20 | 25.59% | 0.2466 |
| Logistic Regression | 56.94% | 0.5378 | 0.21 | **92.96%** | 0.3418 |

### CI/CD Failure Prediction (`TravisTorrent` Python Subset — 300,567 Test Builds)
| Model | Accuracy | Precision | Recall | F1-Score | ROC-AUC | PR-AUC |
|-------|----------|-----------|--------|----------|---------|--------|
| **Random Forest** ⭐ | **97.39%** | 94.75% | 94.74% | **0.9475** | 0.9760 | 0.9568 |
| Logistic Regression | **97.39%** | 94.73% | **94.75%** | 0.9474 | 0.9729 | 0.9503 |
| Gradient Boosting | 97.32% | **94.78%** | 94.41% | 0.9459 | **0.9772** | **0.9602** |

---

## Known Limitations

1. **Class Imbalance in Defect Data**: PyDefectData has a 14.4% buggy commit rate; chronological drift lowers out-of-time ROC-AUC compared to stratified CV, which is why threshold calibration is reported alongside standard metrics.
2. **CI History Availability**: Historical CI features (`prev_build_failed`, `consecutive_failures`, etc.) require prior build history; when unavailable for standalone repositories, defaults/fallbacks are used transparently.
3. **Static Analysis Scope**: Ruff, Mypy, and Bandit identify common lint, type, and security patterns but cannot detect all business-logic or runtime flaws.
4. **Statistical Estimates**: ML predictions indicate relative risk probabilities, not formal proof of software defects.
5. **Private Repositories**: Cloning private Git repositories requires credentials/tokens; the One-Click Patch Committer uses a user-supplied GitHub PAT (`repo` scope).

---

## License

MIT License
