# ApacheJIT Synthetic Benchmark Dataset Documentation

## Overview
This directory contains a representative benchmark dataset based on the **ApacheJIT** (Just-In-Time Defect Prediction) schema, curated by Hossein Keshavarz and Meiyappan Nagappan (Zenodo record 5907847 / GitHub: `hosseinkshvrz/apachejit`).

**Status: Synthetic Representative Dataset**
- Because direct external repository downloads are restricted in this environment, this dataset was synthetically synthesized adhering strictly to the published ApacheJIT schema, empirical distributions, and feature correlations observed in the original Apache software repository studies.

## Dataset Structure
- **File**: `apachejit_dataset.csv`
- **Total Records**: 1,200 commits
- **Projects Represented**: 8 major Apache Java ecosystems (`camel`, `hbase`, `hive`, `spark`, `kafka`, `flink`, `activemq`, `cassandra`)
- **Time Range**: 2016-01-01 to 2022-12-31
- **Class Balance**: ~26.5% bug-inducing (`buggy=1`), ~73.5% clean (`buggy=0`)

## Schema & Metric Definitions
| Column | Type | Category | Description |
| :--- | :--- | :--- | :--- |
| `commit_id` | string (hash) | Metadata | 40-character commit SHA identifier |
| `project` | string | Metadata | Apache ecosystem project name |
| `author_date` | string (ISO-8601) | Temporal | Timestamp when change was committed |
| `year` | integer | Temporal | Calendar year of the commit |
| `la` | integer | Size | Lines of code added in the change |
| `ld` | integer | Size | Lines of code deleted in the change |
| `lt` | integer | Size | Lines of code in the file before change |
| `ns` | integer | Diffusion | Number of modified subsystems |
| `nd` | integer | Diffusion | Number of modified directories |
| `nf` | integer | Diffusion | Number of modified files |
| `entropy` | float | Diffusion | Distribution entropy of changes across files |
| `ndev` | integer | History | Distinct developers who modified affected files |
| `age` | float | History | Average age in days since files were last changed |
| `nuc` | integer | History | Unique previous commits made to affected files |
| `aexp` | integer | Experience | Author's total prior commit experience |
| `arexp` | float | Experience | Author's recent commit experience (weighted decay) |
| `asexp` | integer | Experience | Author's experience with the modified subsystem |
| `fix` | integer (0/1) | Label / Flag | Indicates whether commit is intended as a bug fix |
| `buggy` | integer (0/1) | Target Label | 1 if commit induces a defect (bug-inducing), 0 clean |

## Cross-Language Limitation Note
ApacheJIT was originally extracted from Java repositories. While change-level diffusion and experience metrics (such as entropy, experience, and churn) generalize well across modern version-controlled software projects, language-specific syntactic patterns differ. In this system, cross-language inference on Python commits is marked as experimental.
