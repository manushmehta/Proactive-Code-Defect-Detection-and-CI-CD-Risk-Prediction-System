# TravisTorrent Dataset Documentation

## Overview
This directory contains the CI/CD build failure prediction dataset for Part 3 of the **Proactive Code Defect Detection and CI/CD Risk Prediction System**.

- **File**: `travistorrent_sample_synthetic.csv`
- **Origin / Type**: High-fidelity synthetic dataset modeled after the TravisTorrent schema.
- **Specification Source**: [TravisTorrent Data Format](https://testroots.github.io/travistorrent-site/page_dataformat/) and [Figshare TravisTorrent Dataset 19314170](https://figshare.com/articles/dataset/TravisTorrent/19314170).
- **Reason for Synthetic Generation**: Public Figshare dumps exceed multiple gigabytes or require active authenticated network downloads. To ensure 100% reproducible, standalone, leak-free offline training and automated validation, this benchmark dataset was synthesized adhering strictly to the official TravisTorrent schema.

---

## Schema & Column Definitions

### 1. Build Identifiers & Metadata
| Column | Type | Description |
|---|---|---|
| `tr_build_id` | Integer | Unique identifier for the CI build |
| `gh_project_name` | String | Repository name (`owner/repo`), e.g., `pallets/flask` |
| `gh_lang` | String | Primary programming language (`python`, `java`, `ruby`, `javascript`) |
| `git_branch` | String | Branch name built (e.g., `main`, `feature/issue-102`) |
| `gh_build_started_at` | DateTime | Timestamp of build start (`YYYY-MM-DD HH:MM:SS`) |

### 2. Target Variable
| Column | Type | Values | Description |
|---|---|---|---|
| `tr_status` | String | `passed`, `failed`, `errored` | Raw CI outcome. Converted to binary `is_failed` (1 = `failed`/`errored`, 0 = `passed`). |

### 3. Post-Execution Leakage Features (CRITICAL: NEVER USE IN PREDICTOR)
These features are generated **after or during** build execution. Utilizing them causes severe data leakage:
- `tr_log_num_tests_ok`: Number of tests that passed.
- `tr_log_num_tests_failed`: Number of failed tests in log.
- `tr_log_num_tests_run`: Total tests executed.
- `tr_log_num_tests_skipped`: Skipped test count.
- `tr_log_testduration`: Total duration of test execution (seconds).
- `tr_log_buildduration`: Total duration of the build job (seconds).

> [!WARNING]
> All columns prefixed with `tr_log_*` and `tr_status` are strictly blacklisted from the ML feature matrix in `preprocessing.py`.

### 4. Permitted Pre-Execution Features
Extracted before the build is run:
- `git_num_all_built_commits`: Total commits in the build.
- `git_diff_src_churn`: Total source line insertions and deletions.
- `git_diff_test_churn`: Total test line insertions and deletions.
- `gh_num_commits_on_files_touched`: Cumulative commits on touched files.
- `gh_sloc`: Total repository Source Lines of Code.
- `gh_test_lines_per_kloc`: Test density (test lines per 1,000 SLOC).
- `gh_files_added`: Count of newly added files.
- `gh_files_deleted`: Count of deleted files.
- `gh_files_modified`: Count of modified files.
- `gh_tests_added`: Test files added.
- `gh_tests_deleted`: Test files deleted.
- `gh_test_churn`: Net test code churn.
- `gh_src_churn`: Net source code churn.
- `gh_num_commits_in_push`: Number of commits included in this push.
- `gh_is_pr`: Binary flag (1 if pull request build, 0 if branch push).

### 5. Historical CI Features (Derived Chronologically from Prior Builds Only)
- `prev_build_failed`: 1 if the immediately preceding build for this repository failed, else 0.
- `recent_failure_count`: Number of failed builds in the preceding 5 builds.
- `consecutive_failures`: Number of consecutive failed builds immediately preceding this build.

---

## Dataset Characteristics
- **Total Records**: ~3,000
- **Python Projects**: `pallets/flask`, `psf/requests`, `django/django`, `scikit-learn/scikit-learn`, `tiangolo/fastapi` (~50% of builds)
- **Other Projects**: Java (`spring-projects/spring-boot`, `apache/kafka`), Ruby (`rails/rails`, `jekyll/jekyll`), JS (`facebook/react`)
- **Class Balance**: ~22-26% failures (`failed` or `errored`), accurately reflecting empirical CI failure rates in open-source software.
