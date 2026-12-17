"""Model evaluation for AgriSense: metrics, crop and growth-stage evaluation against field ground truth.

Run from backend/:  python -m evaluation.run_evaluation
It writes backend/data/model_evaluation_report.json. Without enough field-verified records the report says the model
is not validated; it never fills the gap with assumed numbers.
"""
