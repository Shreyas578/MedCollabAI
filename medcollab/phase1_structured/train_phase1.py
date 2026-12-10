"""
Runnable Phase 1 Training & Evaluation Script.

Usage:
    python -m medcollab.phase1_structured.train_phase1
"""

import json
from pathlib import Path
import joblib

from medcollab.config import ARTIFACT_CACHE_DIR, DEFAULT_SYNTHEA_DIR
from medcollab.phase1_structured.data_loader import build_structured_dataset
from medcollab.phase1_structured.missing_info_detector import MissingInfoDetector
from medcollab.phase1_structured.structured_model import StructuredSpecialtyRanker
from medcollab.utils.plots import (
    save_3d_gradient_surface,
    save_confusion_matrix,
    save_training_curves,
)


def main(synthea_dir: str | None = None) -> None:
    print("=== Phase 1: Structured EHR Branch (Synthea + UCI) ===")
    resolved_synthea = Path(synthea_dir) if synthea_dir else (DEFAULT_SYNTHEA_DIR if DEFAULT_SYNTHEA_DIR.exists() else None)
    X, y, quality_report = build_structured_dataset(
        synthea_dir=resolved_synthea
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
    print(json.dumps({k: v for k, v in metrics.items() if k not in ("losses", "accuracies", "y_test", "y_pred")}, indent=2))

    save_training_curves(metrics["losses"], metrics["accuracies"], "Phase1_Structured")
    save_confusion_matrix(metrics["y_test"], metrics["y_pred"], metrics["classes_trained"], "Phase1_Structured")
    save_3d_gradient_surface(metrics["losses"][-1], 0.35, "Phase1_Structured")

    sample_pred = ranker.predict_with_explanation(X.iloc[[0]])
    print("\n[Sample Decision-Support + SHAP Output]")
    print(json.dumps(sample_pred, indent=2))

    out_path = ARTIFACT_CACHE_DIR / "phase1_structured_ranker.joblib"
    joblib.dump(ranker, out_path)
    print(f"\nSaved Phase 1 model artifact to: {out_path}")


if __name__ == "__main__":
    main()

