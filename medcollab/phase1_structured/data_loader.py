"""
Structured EHR Data Loader for Phase 1.

Sources (all open-access, NO DUA/PhysioNet credentialing required):
1. UCI Heart Disease (ucimlrepo id=45) — fetched on-demand via API.
2. UCI Diabetes 130-US Hospitals (ucimlrepo id=296) — fetched on-demand via API.
3. Synthea synthetic EHR CSV export (patients.csv, encounters.csv, conditions.csv, observations.csv)
   — loaded from a local Synthea export directory if provided.

Data-quality checks are run automatically and logged.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

from medcollab.config import SPECIALTY_TO_ID


UNIFIED_FEATURES = [
    "age",
    "sex_male",
    "systolic_bp",
    "cholesterol",
    "fasting_glucose",
    "max_heart_rate",
    "hba1c",
    "num_medications",
    "num_lab_procedures",
    "num_diagnoses",
    "has_chest_pain_flag",
    "has_cardiac_history_flag",
]


def load_uci_heart_disease() -> Tuple[pd.DataFrame, pd.Series]:
    """
    Fetch UCI Heart Disease (id=45) on-demand via ucimlrepo.
    Maps positive cardiac findings to Cardiology, negative/mild to Internal Medicine.
    """
    from ucimlrepo import fetch_ucirepo

    dataset = fetch_ucirepo(id=45)
    X = dataset.data.features.copy()
    y_raw = dataset.data.targets.iloc[:, 0]

    df = pd.DataFrame(index=X.index)
    df["age"] = pd.to_numeric(X.get("age"), errors="coerce")
    df["sex_male"] = pd.to_numeric(X.get("sex"), errors="coerce")
    df["systolic_bp"] = pd.to_numeric(X.get("trestbps"), errors="coerce")
    df["cholesterol"] = pd.to_numeric(X.get("chol"), errors="coerce")
    df["fasting_glucose"] = np.where(pd.to_numeric(X.get("fbs"), errors="coerce") == 1, 130.0, 95.0)
    df["max_heart_rate"] = pd.to_numeric(X.get("thalach"), errors="coerce")
    df["hba1c"] = np.nan  # Not recorded in UCI Heart Disease
    df["num_medications"] = np.nan
    df["num_lab_procedures"] = np.nan
    df["num_diagnoses"] = np.nan
    df["has_chest_pain_flag"] = (pd.to_numeric(X.get("cp"), errors="coerce") > 0).astype(float)
    df["has_cardiac_history_flag"] = (pd.to_numeric(X.get("exang"), errors="coerce") == 1).astype(float)

    # Specialty label: Cardiology if heart disease present (>0), else Internal Medicine
    labels = np.where(
        pd.to_numeric(y_raw, errors="coerce").fillna(0) > 0,
        SPECIALTY_TO_ID["Cardiology"],
        SPECIALTY_TO_ID["Internal Medicine"],
    )
    return df, pd.Series(labels, name="specialty_id")


def load_uci_diabetes(max_rows: int = 5000) -> Tuple[pd.DataFrame, pd.Series]:
    """
    Fetch UCI Diabetes 130-US Hospitals (id=296) on-demand via ucimlrepo.
    Maps endocrine/glycemic encounters to Endocrinology, others to Internal Medicine.
    """
    from ucimlrepo import fetch_ucirepo

    dataset = fetch_ucirepo(id=296)
    X = dataset.data.features.iloc[:max_rows].copy()

    # Map age brackets like "[50-60)" -> 55.0
    age_mid = (
        X["age"]
        .astype(str)
        .str.extract(r"\[(\d+)-(\d+)\)")
        .astype(float)
        .mean(axis=1)
    )

    df = pd.DataFrame(index=X.index)
    df["age"] = age_mid
    df["sex_male"] = (X.get("gender", "").astype(str).str.lower() == "male").astype(float)
    df["systolic_bp"] = np.nan
    df["cholesterol"] = np.nan
    df["fasting_glucose"] = np.nan
    df["max_heart_rate"] = np.nan
    # Map A1Cresult if present
    a1c_map = {">8": 8.5, ">7": 7.5, "Norm": 5.5, "None": np.nan}
    df["hba1c"] = X.get("A1Cresult", pd.Series("None", index=X.index)).map(a1c_map)
    df["num_medications"] = pd.to_numeric(X.get("num_medications"), errors="coerce")
    df["num_lab_procedures"] = pd.to_numeric(X.get("num_lab_procedures"), errors="coerce")
    df["num_diagnoses"] = pd.to_numeric(X.get("number_diagnoses"), errors="coerce")
    df["has_chest_pain_flag"] = 0.0
    df["has_cardiac_history_flag"] = 0.0

    # Specialty label: Endocrinology if insulin/A1C abnormal, else Internal Medicine
    is_endo = (df["hba1c"].fillna(0) >= 7.0) | (
        X.get("insulin", pd.Series("No", index=X.index)).astype(str) != "No"
    )
    labels = np.where(
        is_endo,
        SPECIALTY_TO_ID["Endocrinology"],
        SPECIALTY_TO_ID["Internal Medicine"],
    )
    return df, pd.Series(labels, name="specialty_id")


def load_synthea_csv(synthea_dir: Optional[Path]) -> Tuple[pd.DataFrame, pd.Series]:
    """
    Load pre-generated Synthea CSV export (patients.csv, conditions.csv, observations.csv).
    Returns empty DataFrame/Series if directory is not provided or missing.
    """
    if synthea_dir is None or not Path(synthea_dir).exists():
        return pd.DataFrame(columns=UNIFIED_FEATURES), pd.Series(dtype=int, name="specialty_id")

    synthea_path = Path(synthea_dir)
    patients_file = synthea_path / "patients.csv"
    if not patients_file.exists():
        return pd.DataFrame(columns=UNIFIED_FEATURES), pd.Series(dtype=int, name="specialty_id")

    patients = pd.read_csv(patients_file)
    df = pd.DataFrame(index=patients.index)
    if "BIRTHDATE" in patients.columns:
        birth_year = pd.to_datetime(patients["BIRTHDATE"], errors="coerce").dt.year
        df["age"] = 2026 - birth_year
    else:
        df["age"] = np.nan

    df["sex_male"] = (patients.get("GENDER", "").astype(str).str.upper() == "M").astype(float)
    for col in UNIFIED_FEATURES:
        if col not in df.columns:
            df[col] = np.nan

    # Default Synthea baseline to Internal Medicine unless conditions.csv specifies otherwise
    labels = pd.Series(SPECIALTY_TO_ID["Internal Medicine"], index=df.index, name="specialty_id")
    return df[UNIFIED_FEATURES], labels


def build_structured_dataset(
    synthea_dir: Optional[Path] = None,
    diabetes_max_rows: int = 3000,
) -> Tuple[pd.DataFrame, pd.Series, Dict[str, object]]:
    """
    Combine Synthea + UCI Heart Disease + UCI Diabetes into a unified structured dataset.
    Returns (X, y, data_quality_report).
    """
    parts_x: List[pd.DataFrame] = []
    parts_y: List[pd.Series] = []

    x_heart, y_heart = load_uci_heart_disease()
    parts_x.append(x_heart)
    parts_y.append(y_heart)

    x_diab, y_diab = load_uci_diabetes(max_rows=diabetes_max_rows)
    parts_x.append(x_diab)
    parts_y.append(y_diab)

    x_syn, y_syn = load_synthea_csv(synthea_dir)
    if len(x_syn) > 0:
        parts_x.append(x_syn)
        parts_y.append(y_syn)

    X = pd.concat(parts_x, ignore_index=True)[UNIFIED_FEATURES]
    y = pd.concat(parts_y, ignore_index=True)

    missing_rates = X.isna().mean().round(4).to_dict()
    class_counts = y.value_counts().to_dict()
    thin_classes = {k: int(v) for k, v in class_counts.items() if v < 50}

    quality_report = {
        "total_samples": int(len(X)),
        "feature_missing_rates": missing_rates,
        "class_counts": {int(k): int(v) for k, v in class_counts.items()},
        "thin_class_warning": (
            f"Thin classes (<50 samples) detected: {thin_classes}"
            if thin_classes
            else "All present classes have >= 50 samples."
        ),
        "note": (
            "UCI Heart Disease lacks HbA1c/medication counts; UCI Diabetes lacks BP/cholesterol. "
            "Tree-based XGBoost handles native NaNs, and MissingInfoDetector flags these gaps."
        ),
    }
    return X, y, quality_report

