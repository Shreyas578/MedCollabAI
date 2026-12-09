"""
Missing-Info Detector for Phase 1.

[DECISION SUPPORT OUTPUT]
Identifies missing critical clinical variables (labs, vitals, history) for a patient
record and suggests follow-up data collection items for the clinician.
"""

from typing import Any, Dict, List
import pandas as pd


CRITICAL_FIELDS: Dict[str, str] = {
    "age": "Patient age",
    "systolic_bp": "Systolic blood pressure (mmHg)",
    "cholesterol": "Serum cholesterol (mg/dL)",
    "fasting_glucose": "Fasting blood glucose (mg/dL)",
    "max_heart_rate": "Heart rate / exercise tolerance",
    "hba1c": "HbA1c (%)",
    "num_medications": "Active medication count",
}


class MissingInfoDetector:
    """Detects missing clinical fields and computes a record completeness score."""

    def __init__(self, required_fields: Dict[str, str] = CRITICAL_FIELDS):
        self.required_fields = required_fields

    def inspect_record(self, record: pd.Series) -> Dict[str, Any]:
        """
        Inspect a single patient row and return missing-info flags.

        [DECISION SUPPORT OUTPUT] — Flags missing data; does not infer or diagnose.
        """
        missing_keys: List[str] = []
        suggested_workup: List[str] = []

        for field, description in self.required_fields.items():
            val = record.get(field, None)
            if val is None or pd.isna(val):
                missing_keys.append(field)
                suggested_workup.append(f"Consider obtaining: {description}")

        total = len(self.required_fields)
        completeness = round((total - len(missing_keys)) / max(total, 1), 4)

        return {
            "completeness_score": completeness,
            "missing_field_count": len(missing_keys),
            "missing_fields": missing_keys,
            "suggested_workup_flags": suggested_workup,
        }

    def inspect_batch(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Run missing-info detection across a DataFrame of patient records."""
        return [self.inspect_record(row) for _, row in df.iterrows()]

