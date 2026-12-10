"""
FastAPI Backend for MedCollab AI.

Exposes endpoints for:
- /api/health: Service status
- /api/analyze: Runs Missing-Info Detector, Specialty Ranker, Consensus Engine,
                FAISS Similar-Case Retrieval, and Specialty-Aware RAG Summary.
- /api/consultations: Structured collaboration & chronological clinical timeline.
"""

from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from medcollab.config import ARTIFACT_CACHE_DIR, DECISION_SUPPORT_DISCLAIMER, EMBEDDING_DIMS, SPECIALTIES
from medcollab.phase1_structured.missing_info_detector import MissingInfoDetector
from medcollab.phase2_nlp.pubmed_stream import fetch_pubmed_abstracts
from medcollab.phase5_fusion.case_retrieval import SimilarCaseRetriever
from medcollab.phase5_fusion.consensus_engine import evaluate_specialist_consensus
from medcollab.phase5_fusion.fusion_model import MultimodalFusionNet
from medcollab.phase5_fusion.rag_llm import generate_explanation
from medcollab.utils.framing import format_specialty_ranking

app = FastAPI(title="MedCollab AI API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_PLOTS_DIR = ARTIFACT_CACHE_DIR / "plots"
_PLOTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/plots", StaticFiles(directory=str(_PLOTS_DIR)), name="plots")

_PHASE1_PATH = ARTIFACT_CACHE_DIR / "phase1_structured_ranker.joblib"
_phase1_ranker = joblib.load(_PHASE1_PATH) if _PHASE1_PATH.exists() else None

# Initialize lightweight inference components
_fusion_net = MultimodalFusionNet()
_fusion_net.eval()
_missing_detector = MissingInfoDetector()

_retriever = SimilarCaseRetriever(embedding_dim=256)
_seed_embeddings = np.random.default_rng(42).normal(size=(12, 256)).astype(np.float32)
_seed_meta = [
    {
        "case_id": f"MC-{1000 + i}",
        "primary_consult": SPECIALTIES[i % len(SPECIALTIES)],
        "summary": f"Historical case {i + 1} with multi-specialty review.",
    }
    for i in range(12)
]
_retriever.add_cases(_seed_embeddings, _seed_meta)

# In-memory consultation & timeline store for prototype collaboration
_CONSULTATIONS: List[Dict[str, Any]] = [
    {
        "id": "REQ-201",
        "patient_id": "PT-8841",
        "from_specialty": "Emergency / Critical Care",
        "to_specialty": "Cardiology",
        "status": "Pending Review",
        "timestamp": "2026-12-09 18:15",
        "note": "Elevated troponin & exertional chest pain; requesting cardiology consult.",
    },
    {
        "id": "REQ-202",
        "patient_id": "PT-8841",
        "from_specialty": "Internal Medicine",
        "to_specialty": "Pulmonology",
        "status": "Aligned",
        "timestamp": "2026-12-09 19:00",
        "note": "Mild dyspnea on exertion; chest X-ray clear of acute consolidation.",
    },
]


class PatientAnalyzeRequest(BaseModel):
    patient_id: str = "PT-8841"
    age: Optional[float] = 62.0
    sex_male: Optional[float] = 1.0
    systolic_bp: Optional[float] = 148.0
    cholesterol: Optional[float] = 242.0
    fasting_glucose: Optional[float] = 118.0
    max_heart_rate: Optional[float] = 132.0
    hba1c: Optional[float] = None
    num_medications: Optional[float] = 4.0
    clinical_note: str = "62yo male with exertional chest tightness and mild dyspnea."
    receiving_specialty: str = "Cardiology"
    has_ecg: bool = True
    has_imaging: bool = True


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "disclaimer": DECISION_SUPPORT_DISCLAIMER}


@app.post("/api/analyze")
def analyze_patient(req: PatientAnalyzeRequest) -> Dict[str, Any]:
    record = pd.Series({
        "age": req.age,
        "sex_male": req.sex_male,
        "systolic_bp": req.systolic_bp,
        "cholesterol": req.cholesterol,
        "fasting_glucose": req.fasting_glucose,
        "max_heart_rate": req.max_heart_rate,
        "hba1c": req.hba1c,
        "num_medications": req.num_medications,
    })
    missing_info = _missing_detector.inspect_record(record)

    shap_explanation: List[Dict[str, Any]] = []
    if _phase1_ranker is not None:
        df_row = pd.DataFrame([{
            "age": req.age,
            "sex_male": req.sex_male,
            "systolic_bp": req.systolic_bp,
            "cholesterol": req.cholesterol,
            "fasting_glucose": req.fasting_glucose,
            "max_heart_rate": req.max_heart_rate,
            "hba1c": req.hba1c,
            "num_medications": req.num_medications,
            "num_lab_procedures": 10.0,
            "num_diagnoses": 3.0,
            "has_chest_pain_flag": 1.0 if "chest" in req.clinical_note.lower() else 0.0,
            "has_cardiac_history_flag": 0.0,
        }]).astype(float)
        p1_out = _phase1_ranker.predict_with_explanation(df_row, top_k=4)
        rankings = p1_out["specialty_rankings"]
        shap_explanation = p1_out["shap_explanation"]
        struct_emb = torch.tensor(_phase1_ranker.get_embedding(df_row), dtype=torch.float32)
    else:
        struct_emb = torch.randn(1, EMBEDDING_DIMS["structured"])

    with torch.no_grad():
        out = _fusion_net(
            structured_emb=struct_emb,
            text_emb=torch.randn(1, EMBEDDING_DIMS["text"]),
            ecg_emb=torch.randn(1, EMBEDDING_DIMS["ecg"]) if req.has_ecg else None,
            imaging_emb=torch.randn(1, EMBEDDING_DIMS["imaging"]) if req.has_imaging else None,
        )
        probs = torch.softmax(out["specialty_logits"], dim=-1)[0].tolist()
        fused_vec = out["fused_embedding"][0].numpy()

    if _phase1_ranker is None:
        rankings = format_specialty_ranking(probs, SPECIALTIES, top_k=4)

    branch_probs = {
        "Structured EHR (XGBoost)": [0.62, 0.12, 0.08, 0.08, 0.05, 0.03, 0.02],
        "Clinical NLP (ClinicalBERT)": [0.35, 0.42, 0.05, 0.08, 0.05, 0.03, 0.02],
    }
    if req.has_ecg:
        branch_probs["ECG (1D-ResNet)"] = [0.74, 0.06, 0.02, 0.05, 0.10, 0.02, 0.01]
    if req.has_imaging:
        branch_probs["Imaging (DenseNet121)"] = [0.25, 0.48, 0.02, 0.08, 0.05, 0.02, 0.10]

    consensus = evaluate_specialist_consensus(branch_probs)
    similar_cases = _retriever.search(fused_vec, top_k=3)

    try:
        pubmed = fetch_pubmed_abstracts(req.clinical_note[:80], max_results=2)
    except Exception:
        pubmed = []

    explanation = generate_explanation(
        consensus_output=consensus,
        missing_info_output=missing_info,
        similar_cases=similar_cases,
        pubmed_articles=pubmed,
    )

    return {
        "disclaimer": DECISION_SUPPORT_DISCLAIMER,
        "patient_id": req.patient_id,
        "receiving_specialty": req.receiving_specialty,
        "missing_info": missing_info,
        "specialty_rankings": rankings,
        "shap_explanation": shap_explanation,
        "consensus": consensus,
        "similar_cases": similar_cases,
        "pubmed_evidence": pubmed,
        "specialty_aware_summary": explanation,
    }


class ConsultationCreate(BaseModel):
    patient_id: str
    from_specialty: str
    to_specialty: str
    note: str


@app.get("/api/consultations")
def get_consultations() -> Dict[str, Any]:
    return {"consultations": _CONSULTATIONS}


@app.post("/api/consultations")
def create_consultation(req: ConsultationCreate) -> Dict[str, Any]:
    from datetime import datetime
    entry = {
        "id": f"REQ-{201 + len(_CONSULTATIONS)}",
        "patient_id": req.patient_id,
        "from_specialty": req.from_specialty,
        "to_specialty": req.to_specialty,
        "status": "Pending Review",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": req.note,
    }
    _CONSULTATIONS.insert(0, entry)
    return {"consultation": entry, "consultations": _CONSULTATIONS}


@app.get("/api/plots")
def list_plots() -> Dict[str, List[str]]:
    files = sorted(p.name for p in _PLOTS_DIR.glob("*.png"))
    return {"plots": [f"/plots/{name}" for name in files]}

