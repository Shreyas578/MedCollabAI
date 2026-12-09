"""
Runnable Phase 1 Training & Evaluation Script.

Usage:
    python -m medcollab.phase1_structured.train_phase1
"""

import json
from pathlib import Path
import joblib

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase1_structured.data_loader import build_structured_dataset
from medcollab.phase1_structured.missing_info_detector import MissingInfoDetector
from medcollab.phase1_structured.structured_model import StructuredSpecialtyRanker


def main(synthea_dir: str | None = None) -> None:
    print("=== Phase 1: Structured EHR Branch (Synthea + UCI) ===")
    X, y, quality_report = build_structured_dataset(
        synthea_dir=Path(synthea_dir) if synthea_dir else None
    )
    print("\n[Data Quality Report]")
    print(json.dumps(quality_report, indent=2))

    detector = MissingInfoDetector()
    sample_missing = detector.inspect_record(X.iloc[0])
    print("\n[Sample Missing-Info Detector Output]")
    print(json.dumps(sample_missing, indent=2))

    ranker = StructuredSpecialtyRanker()
    metrics = ranker.fit_and_evaluate(X, y)
    print("\n[Held-Out Evaluation Metrics]")
    print(json.dumps(metrics, indent=2))

    sample_pred = ranker.predict_with_explanation(X.iloc[[0]])
    print("\n[Sample Decision-Support + SHAP Output]")
    print(json.dumps(sample_pred, indent=2))

    out_path = ARTIFACT_CACHE_DIR / "phase1_structured_ranker.joblib"
    joblib.dump(ranker, out_path)
    print(f"\nSaved Phase 1 model artifact to: {out_path}")


if __name__ == "__main__":
    main()

