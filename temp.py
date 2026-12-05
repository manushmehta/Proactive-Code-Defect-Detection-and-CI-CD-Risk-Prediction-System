from ml.defect_prediction.inference import DefectPredictor


# Load your existing trained model and fitted preprocessor.
predictor = DefectPredictor(dataset_type="pydefect")

if predictor.model is None:
    raise RuntimeError(
        "Trained PyDefect model not found. Check models/defect/."
    )

if not getattr(predictor.preprocessor, "is_fitted_", False):
    raise RuntimeError(
        "The fitted preprocessor was not loaded. "
        "Check pydefect_preprocessor.joblib."
    )


# Test Case 1: Lower-complexity code profile.
low_risk_features = {
    "loc": 100,
    "lloc": 70,
    "sloc": 80,
    "comments": 15,
    "blank": 10,
    "cyclomatic_complexity": 2,
    "max_cyclomatic_complexity": 3,
    "maintainability_index": 90,
    "halstead_volume": 200,
    "halstead_difficulty": 3,
    "halstead_effort": 600,
    "num_functions": 8,
    "num_classes": 2,
    "lint_errors": 0,
    "security_warnings": 0,
    "type_errors": 0,
    "lines_added": 10,
    "lines_deleted": 2,
}


# Test Case 2: Higher-complexity code profile.
high_risk_features = {
    "loc": 5000,
    "lloc": 4000,
    "sloc": 4500,
    "comments": 100,
    "blank": 400,
    "cyclomatic_complexity": 15,
    "max_cyclomatic_complexity": 30,
    "maintainability_index": 25,
    "halstead_volume": 12000,
    "halstead_difficulty": 25,
    "halstead_effort": 300000,
    "num_functions": 200,
    "num_classes": 40,
    "lint_errors": 100,
    "security_warnings": 20,
    "type_errors": 50,
    "lines_added": 2000,
    "lines_deleted": 1000,
}


# Run predictions.
test_cases = {
    "Lower-complexity profile": low_risk_features,
    "Higher-complexity profile": high_risk_features,
}

for test_name, features in test_cases.items():

    result = predictor.predict_single(features)

    print("\n" + "=" * 60)
    print(test_name)
    print("=" * 60)

    print("Input features:")
    for name, value in result.details["input_sample"].items():
        print(f"  {name}: {value}")

    print(f"\nDefect probability: {result.defect_probability:.2%}")
    print(f"Predicted class: {result.raw_prediction}")
    print(f"Risk level: {result.risk_level}")
    print(f"Model: {result.model_name}")

    if result.missing_features_imputed:
        print("WARNING: Missing features were imputed:")
        print(result.missing_features_imputed)
    else:
        print("All expected features were supplied.")