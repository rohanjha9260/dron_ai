# ML Engine Architecture

Located in `ml_engine/`:
- **Canonical 13-D Feature Vector**: `[cgpa, attendance_pct, active_backlogs, dsa_score, python_prof, cpp_prof, aiml_knowledge, total_commits, problems_solved, contest_rating, project_count, communication_score, internship_exp]`.
- **Artifact Integrity**: `xgboost_placement.pkl`, `scaler.pkl`, and `marks_predictor.pkl` are verified against `.sha256` sidecars (`ml_engine/artifacts/integrity.py`) and fail closed on mismatch.
- **Fast Single-Row Inference**: `PlacementPredictor.predict()` caches the XGBoost booster (`inplace_predict`) and `StandardScaler` vectors (`mean_`, `scale_`) to meet the `<5ms` SLA.
- **Explainability**: `ShapExplainer` (`ml_engine/explainability/shap_explainer.py`) computes per-feature SHAP values when `include_shap=True`.
- **Versioning & Lineage**: `ml_engine/versioning/registry.py` provides `get_model_manifest()`, `log_training_run()` (MLflow + local JSON fallback), and `list_training_runs()`.
