"""
MTSamples Clinical Text Loader for Phase 2.

Streams from Hugging Face Datasets (`streaming=True`) when available, or loads a local
`mtsamples.csv` if provided. Explicitly flags thin specialty classes (<50 samples).
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pandas as pd

from medcollab.config import SPECIALTY_TO_ID

# Map MTSamples medical_specialty strings to MedCollab target specialties
MTSAMPLES_SPECIALTY_MAP: Dict[str, str] = {
    "Cardiovascular / Pulmonary": "Cardiology",
    "Pulmonary": "Pulmonology",
    "Endocrinology": "Endocrinology",
    "General Medicine": "Internal Medicine",
    "Emergency Room Reports": "Emergency / Critical Care",
    "Neurology": "Neurology",
    "Radiology": "Radiology",
}


def load_mtsamples(
    local_csv: Optional[Path] = None,
    hf_dataset_name: str = "rungalileo/mtsamples",
    max_samples: int = 2000,
) -> Tuple[List[str], List[int], Dict[str, object]]:
    """
    Load MTSamples transcriptions mapped to MedCollab specialties.
    Uses Hugging Face `streaming=True` by default to avoid bulk downloads.
    """
    texts: List[str] = []
    labels: List[int] = []

    if local_csv is not None and Path(local_csv).exists():
        df = pd.read_csv(local_csv)
        for _, row in df.iterrows():
            spec = str(row.get("medical_specialty", "")).strip()
            text = str(row.get("transcription", "")).strip()
            if spec in MTSAMPLES_SPECIALTY_MAP and len(text) > 30:
                texts.append(text)
                labels.append(SPECIALTY_TO_ID[MTSAMPLES_SPECIALTY_MAP[spec]])
                if len(texts) >= max_samples:
                    break
    else:
        from datasets import load_dataset

        stream = load_dataset(hf_dataset_name, split="train", streaming=True)
        for row in stream:
            spec = str(row.get("medical_specialty", "")).strip()
            text = str(row.get("transcription", "")).strip()
            if spec in MTSAMPLES_SPECIALTY_MAP and len(text) > 30:
                texts.append(text)
                labels.append(SPECIALTY_TO_ID[MTSAMPLES_SPECIALTY_MAP[spec]])
                if len(texts) >= max_samples:
                    break

    counts = pd.Series(labels).value_counts().to_dict() if labels else {}
    thin_classes = {int(k): int(v) for k, v in counts.items() if v < 50}
    report = {
        "total_samples": len(texts),
        "class_counts": {int(k): int(v) for k, v in counts.items()},
        "thin_class_warning": (
            f"Thin classes (<50 samples) detected: {thin_classes}. "
            "Consider merging or collecting more samples before relying on these classes."
            if thin_classes
            else "All present classes have >= 50 samples."
        ),
    }
    return texts, labels, report

