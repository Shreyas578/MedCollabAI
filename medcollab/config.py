"""
Central configuration for MedCollab AI.

Defines shared specialty taxonomies, embedding dimensions, cache paths for small derived
artifacts (never raw bulk datasets), and decision-support framing constants.
"""

from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
ARTIFACT_CACHE_DIR = PROJECT_ROOT / "artifacts_cache"
ARTIFACT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_SYNTHEA_DIR = PROJECT_ROOT / "synthea"

# Target clinical specialties for the Specialty Ranker
SPECIALTIES = [
    "Cardiology",
    "Pulmonology",
    "Endocrinology",
    "Internal Medicine",
    "Emergency / Critical Care",
    "Neurology",
    "Radiology",
    "Gastroenterology",
    "Nephrology",
    "Ophthalmology",
    "Orthopedics",
    "Urology",
    "Hematology",
    "ENT / Otolaryngology",
    "Dermatology",
    "Obstetrics / Gynecology",
    "Psychiatry / Psychology",
    "Oncology",
    "Rheumatology",
    "Pediatrics / Neonatology",
    "Surgery",
    "Neurosurgery",
    "Physical Medicine / Rehab",
    "Allergy / Immunology",
]

SPECIALTY_TO_ID = {name: idx for idx, name in enumerate(SPECIALTIES)}
ID_TO_SPECIALTY = {idx: name for idx, name in enumerate(SPECIALTIES)}

# Shared embedding dimensions per branch before fusion
EMBEDDING_DIMS = {
    "structured": 64,
    "text": 768,      # ClinicalBERT / BioBERT hidden size
    "ecg": 128,       # 1D-ResNet embedding size
    "imaging": 1024,  # DenseNet121 feature size (or 768 for ViT-base)
}

FUSED_EMBEDDING_DIM = 256

# Non-diagnostic disclaimer attached to all decision-support outputs
DECISION_SUPPORT_DISCLAIMER = (
    "DECISION SUPPORT ONLY: These outputs represent statistical flags, specialty rankings, "
    "and retrieved evidence for clinician review. They do NOT constitute a medical diagnosis. "
    "The treating clinician remains the final decision-maker."
)

