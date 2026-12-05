import csv
import random
from datetime import datetime, timedelta

def generate_travistorrent_dataset(output_path: str, n_samples: int = 3000, seed: int = 42):
    random.seed(seed)
    
    projects = [
        {"name": "pallets/flask", "lang": "python", "base_fail_rate": 0.18, "sloc_base": 15000},
        {"name": "psf/requests", "lang": "python", "base_fail_rate": 0.15, "sloc_base": 12000},
        {"name": "django/django", "lang": "python", "base_fail_rate": 0.22, "sloc_base": 240000},
        {"name": "scikit-learn/scikit-learn", "lang": "python", "base_fail_rate": 0.25, "sloc_base": 180000},
        {"name": "tiangolo/fastapi", "lang": "python", "base_fail_rate": 0.17, "sloc_base": 22000},
        {"name": "spring-projects/spring-boot", "lang": "java", "base_fail_rate": 0.24, "sloc_base": 310000},
        {"name": "apache/kafka", "lang": "java", "base_fail_rate": 0.28, "sloc_base": 420000},
        {"name": "rails/rails", "lang": "ruby", "base_fail_rate": 0.26, "sloc_base": 280000},
        {"name": "jekyll/jekyll", "lang": "ruby", "base_fail_rate": 0.19, "sloc_base": 35000},
        {"name": "facebook/react", "lang": "javascript", "base_fail_rate": 0.21, "sloc_base": 190000},
    ]
    
    start_date = datetime(2023, 1, 1, 8, 0, 0)
    
    fieldnames = [
        # Metadata / Identifiers
        "tr_build_id",
        "gh_project_name",
        "gh_lang",
        "git_branch",
        "gh_build_started_at",
        # Target
        "tr_status",
        # Post-execution leakage features (MUST NOT BE USED BY PREDICTOR)
        "tr_log_num_tests_ok",
        "tr_log_num_tests_failed",
        "tr_log_num_tests_run",
        "tr_log_num_tests_skipped",
        "tr_log_testduration",
        "tr_log_buildduration",
        # Legitimate Pre-execution Git / PR features
        "git_num_all_built_commits",
        "git_diff_src_churn",
        "git_diff_test_churn",
        "gh_num_commits_on_files_touched",
        "gh_sloc",
        "gh_test_lines_per_kloc",
        "gh_files_added",
        "gh_files_deleted",
        "gh_files_modified",
        "gh_tests_added",
        "gh_tests_deleted",
        "gh_test_churn",
        "gh_src_churn",
        "gh_num_commits_in_push",
        "gh_is_pr",
        # Historical CI features (strictly from prior builds)
        "prev_build_failed",
        "recent_failure_count",
        "consecutive_failures"
    ]
    
    # Track historical state per project
    project_history = {
        p["name"]: {
            "recent_statuses": [], # last 5
            "consecutive_fails": 0,
            "last_time": start_date + timedelta(hours=random.randint(1, 24))
        }
        for p in projects
    }
    
    rows = []
    
    for build_id in range(100001, 100001 + n_samples):
        proj = random.choice(projects)
        pname = proj["name"]
        lang = proj["lang"]
        hist = project_history[pname]
        
        # Advance timestamp
        delta_hours = random.expovariate(1.0 / 8.0) # avg 8 hours between project builds
        hist["last_time"] += timedelta(hours=max(0.5, delta_hours))
        timestamp_str = hist["last_time"].strftime("%Y-%m-%d %H:%M:%S")
        
        # Branch & PR
        is_pr = 1 if random.random() < 0.65 else 0
        branch = "main" if (not is_pr and random.random() < 0.8) else f"feature/issue-{random.randint(100, 999)}"
        
        # Historical features before this build
        prev_failed = 1 if (hist["recent_statuses"] and hist["recent_statuses"][-1] in ('failed', 'errored')) else 0
        recent_fail_count = sum(1 for s in hist["recent_statuses"] if s in ('failed', 'errored'))
        consec_fails = hist["consecutive_fails"]
        
        # Git / PR metrics
        commits_in_push = random.choices([1, 2, 3, 4, 5, 8, 12], weights=[40, 25, 15, 10, 5, 3, 2])[0]
        commits_touched = max(commits_in_push, int(commits_in_push * random.uniform(1.0, 3.5)))
        built_commits = commits_in_push + random.randint(0, 2)
        
        files_modified = max(1, int(random.expovariate(1.0 / 4.0)))
        files_added = int(random.expovariate(1.0 / 1.5)) if random.random() < 0.4 else 0
        files_deleted = int(random.expovariate(1.0 / 1.0)) if random.random() < 0.25 else 0
        
        src_churn = files_modified * random.randint(5, 45) + files_added * random.randint(20, 150)
        test_churn = int(src_churn * random.choice([0.0, 0.1, 0.3, 0.6, 1.2, 2.0]))
        
        tests_added = int(test_churn / 25) if (test_churn > 0 and random.random() < 0.5) else 0
        tests_deleted = int(tests_added * random.uniform(0.1, 0.5)) if tests_added > 0 and random.random() < 0.3 else 0
        
        sloc = proj["sloc_base"] + random.randint(-500, 2500)
        test_lines_per_kloc = round(random.uniform(120.0, 480.0), 2)
        
        diff_src_churn = src_churn + random.randint(-5, 15)
        diff_test_churn = test_churn + random.randint(-3, 10)
        
        # Determine failure probability based on domain risk factors
        fail_prob = proj["base_fail_rate"]
        
        # Higher churn increases risk
        if src_churn > 250:
            fail_prob += 0.15
        elif src_churn > 100:
            fail_prob += 0.08
            
        # Tests modified or added helps lower risk slightly, or high test churn with 0 test additions increases risk
        if test_churn == 0 and src_churn > 80:
            fail_prob += 0.12 # untested code churn
        elif test_churn > 0 and src_churn > 0 and (test_churn / src_churn) > 0.5:
            fail_prob -= 0.06 # good test coverage on change
            
        # PR builds slightly higher failure rate
        if is_pr:
            fail_prob += 0.05
            
        # Prior failures strongly predict current failure
        if consec_fails >= 2:
            fail_prob += 0.32
        elif consec_fails == 1:
            fail_prob += 0.18
            
        if files_modified > 10:
            fail_prob += 0.10
            
        fail_prob = max(0.04, min(0.88, fail_prob))
        
        # Outcome
        is_failure = random.random() < fail_prob
        if is_failure:
            tr_status = "errored" if random.random() < 0.2 else "failed"
            hist["consecutive_fails"] += 1
        else:
            tr_status = "passed"
            hist["consecutive_fails"] = 0
            
        # Update history
        hist["recent_statuses"].append(tr_status)
        if len(hist["recent_statuses"]) > 5:
            hist["recent_statuses"].pop(0)
            
        # Post-execution metrics (leakage metrics)
        total_tests = int(sloc * (test_lines_per_kloc / 1000.0) / 15.0) + random.randint(10, 50)
        if tr_status == "passed":
            tests_failed = 0
            tests_ok = total_tests
            tests_skipped = random.randint(0, 5)
            build_duration = random.randint(60, 480)
            test_duration = int(build_duration * random.uniform(0.4, 0.8))
        elif tr_status == "failed":
            tests_failed = random.randint(1, max(1, int(total_tests * 0.15)))
            tests_ok = total_tests - tests_failed
            tests_skipped = random.randint(0, 8)
            build_duration = random.randint(45, 600)
            test_duration = int(build_duration * random.uniform(0.4, 0.8))
        else: # errored (syntax / dependency / setup failure before tests finish)
            tests_failed = 0
            tests_ok = random.randint(0, int(total_tests * 0.2))
            tests_skipped = 0
            build_duration = random.randint(15, 120)
            test_duration = int(build_duration * 0.1)
            
        tests_run = tests_ok + tests_failed
        
        row = {
            "tr_build_id": build_id,
            "gh_project_name": pname,
            "gh_lang": lang,
            "git_branch": branch,
            "gh_build_started_at": timestamp_str,
            "tr_status": tr_status,
            "tr_log_num_tests_ok": tests_ok,
            "tr_log_num_tests_failed": tests_failed,
            "tr_log_num_tests_run": tests_run,
            "tr_log_num_tests_skipped": tests_skipped,
            "tr_log_testduration": test_duration,
            "tr_log_buildduration": build_duration,
            "git_num_all_built_commits": built_commits,
            "git_diff_src_churn": diff_src_churn,
            "git_diff_test_churn": diff_test_churn,
            "gh_num_commits_on_files_touched": commits_touched,
            "gh_sloc": sloc,
            "gh_test_lines_per_kloc": test_lines_per_kloc,
            "gh_files_added": files_added,
            "gh_files_deleted": files_deleted,
            "gh_files_modified": files_modified,
            "gh_tests_added": tests_added,
            "gh_tests_deleted": tests_deleted,
            "gh_test_churn": test_churn,
            "gh_src_churn": src_churn,
            "gh_num_commits_in_push": commits_in_push,
            "gh_is_pr": is_pr,
            "prev_build_failed": prev_failed,
            "recent_failure_count": recent_fail_count,
            "consecutive_failures": consec_fails
        }
        rows.append(row)
        
    # Sort chronologically by build started at
    rows.sort(key=lambda x: x["gh_build_started_at"])
    
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        
    print(f"Dataset generated at {output_path} with {len(rows)} rows.")

if __name__ == "__main__":
    generate_travistorrent_dataset("e:/Final Year Project/data/travistorrent/travistorrent_sample_synthetic.csv")
