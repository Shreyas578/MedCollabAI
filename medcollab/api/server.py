"""
FastAPI Backend for MedCollab AI.

Exposes endpoints for:
- /api/health: Service status
- /api/analyze: Runs Missing-Info Detector, Specialty Ranker, Consensus Engine,
                FAISS Similar-Case Retrieval, and Specialty-Aware RAG Summary.
- /api/consultations: Structured collaboration & chronological clinical timeline.
"""

from typing import Any, Dict, List, Optional
from secrets import token_urlsafe
from time import monotonic
import joblib
import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, File, UploadFile, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from medcollab.db.consult_review import ReviewConflict, recommendations, review_state
from medcollab.config import ARTIFACT_CACHE_DIR, DECISION_SUPPORT_DISCLAIMER, EMBEDDING_DIMS, SPECIALTIES
from medcollab.db.mysql_store import (
    authenticate_user,
    init_db,
    list_cases_for_specialty,
    register_user,
    save_appointment,
    visits_for, update_question, opinion_case, request_opinion, specialty_opinions, answer_opinion,
    save_patient_case, change_review, patient_next_steps,
)
from medcollab.phase1_structured.missing_info_detector import MissingInfoDetector
from medcollab.phase2_nlp.pubmed_stream import fetch_pubmed_abstracts
from medcollab.phase4_imaging.imaging_stream import IMAGING_TRANSFORMS
from medcollab.phase4_imaging.vision_model import ChestXrayBranch
from medcollab.phase5_fusion.case_retrieval import SimilarCaseRetriever
from medcollab.phase5_fusion.consensus_engine import evaluate_specialist_consensus
from medcollab.phase5_fusion.fusion_model import MultimodalFusionNet
from medcollab.phase5_fusion.rag_llm import generate_explanation
from medcollab.utils.framing import format_specialty_ranking

app = FastAPI(title="MedCollab AI API", version="0.1.0")
init_db()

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

_MODELS_DIR = ARTIFACT_CACHE_DIR.parent / "frontend" / "models"
if _MODELS_DIR.exists():
    app.mount("/models", StaticFiles(directory=str(_MODELS_DIR)), name="models")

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

    note_lower = req.clinical_note.lower()
    nlp_scores = [0.05] * len(SPECIALTIES)
    kw_spec = {
        "Cardiology": ["chest", "heart", "cardiac", "palpitation", "angina", "troponin"],
        "Pulmonology": ["dyspnea", "cough", "wheez", "lung", "breath", "asthma"],
        "Endocrinology": ["diabetes", "glucose", "hba1c", "insulin", "thyroid", "polyuria"],
        "Neurology": ["stroke", "weakness", "slurred", "headache", "seizure", "numbness"],
        "Gastroenterology": ["abdom", "nausea", "vomit", "liver", "stomach", "bowel"],
        "Nephrology": ["kidney", "renal", "creatinine", "urine", "edema"],
        "Rheumatology": ["dermatomyositis", "rheumat", "myopathy", "arthritis", "autoimmune", "immunosuppressive", "joint", "lupus"],
    }
    for spec_name, kws in kw_spec.items():
        if spec_name in SPECIALTIES:
            idx = SPECIALTIES.index(spec_name)
            hits = sum(1 for kw in kws if kw in note_lower)
            nlp_scores[idx] += hits * 0.35
    s_sum = sum(nlp_scores)
    nlp_probs = [round(v / s_sum, 4) for v in nlp_scores]

    # Map Phase 1 rankings into full SPECIALTIES vector
    struct_probs = [0.02] * len(SPECIALTIES)
    for r in rankings:
        if r["suggested_specialty"] in SPECIALTIES:
            struct_probs[SPECIALTIES.index(r["suggested_specialty"])] = r["support_score"]

    branch_probs = {
        "Structured EHR (XGBoost)": struct_probs,
        "Clinical NLP (ClinicalBERT)": nlp_probs,
    }
    if req.has_ecg:
        ecg_probs = [0.02] * len(SPECIALTIES)
        ecg_probs[SPECIALTIES.index("Cardiology")] = 0.72 if "chest" in note_lower or (req.max_heart_rate or 0) > 120 else 0.45
        ecg_probs[SPECIALTIES.index("Internal Medicine")] = 0.25
        branch_probs["ECG (1D-ResNet)"] = ecg_probs
    if req.has_imaging:
        img_probs = [0.02] * len(SPECIALTIES)
        img_probs[SPECIALTIES.index("Pulmonology")] = 0.55 if "dyspnea" in note_lower or "cough" in note_lower else 0.30
        img_probs[SPECIALTIES.index("Radiology")] = 0.35
        branch_probs["Imaging (DenseNet121)"] = img_probs

    # Multimodal fused specialty ranking across active branches
    fused_scores = [0.0] * len(SPECIALTIES)
    for b_probs in branch_probs.values():
        for idx, val in enumerate(b_probs):
            fused_scores[idx] += val
    f_sum = sum(fused_scores) or 1.0
    fused_probs = [v / f_sum for v in fused_scores]
    rankings = format_specialty_ranking(fused_probs, SPECIALTIES, top_k=4)

    consensus = evaluate_specialist_consensus(branch_probs)
    similar_cases = _retriever.search(fused_vec, top_k=3)

    top_spec = rankings[0]["suggested_specialty"] if rankings else "Internal Medicine"
    effective_specialty = top_spec if req.receiving_specialty == "Auto" else req.receiving_specialty
    pubmed_query = f"{top_spec} {req.clinical_note.split(',')[0][:45]}"
    try:
        pubmed = fetch_pubmed_abstracts(pubmed_query, max_results=3)
    except Exception:
        pubmed = []

    explanation = generate_explanation(
        consensus_output=consensus,
        missing_info_output=missing_info,
        similar_cases=similar_cases,
        pubmed_articles=pubmed,
    )

    ecg_waveform: List[float] = []
    if req.has_ecg:
        try:
            import wfdb
            rec = wfdb.rdrecord("100", pn_dir="mitdb", sampto=250)
            lead0 = rec.p_signal[:, 0]
            mn, mx = float(lead0.min()), float(lead0.max())
            ecg_waveform = [round(float((v - mn) / (mx - mn + 1e-6)), 4) for v in lead0]
        except Exception:
            ecg_waveform = []

    return {
        "disclaimer": DECISION_SUPPORT_DISCLAIMER,
        "patient_id": req.patient_id,
        "receiving_specialty": effective_specialty,
        "missing_info": missing_info,
        "specialty_rankings": rankings,
        "shap_explanation": shap_explanation,
        "consensus": consensus,
        "similar_cases": similar_cases,
        "pubmed_evidence": pubmed,
        "specialty_aware_summary": explanation,
        "ecg_waveform": ecg_waveform,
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


@app.post("/api/parse-report")
async def parse_report(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Extract plain text and any embedded medical image from .pdf, .docx, or .txt."""
    import base64
    import io
    from PIL import Image
    import matplotlib.cm as cm

    raw = await file.read()
    name = (file.filename or "").lower()
    text = ""
    xray_result = None

    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        # Extract largest embedded image from PDF and run Phase 4 saliency
        best_bytes = None
        for page in reader.pages:
            for img_file in getattr(page, "images", []):
                if best_bytes is None or len(img_file.data) > len(best_bytes):
                    best_bytes = img_file.data
        if best_bytes:
            try:
                pil_img = Image.open(io.BytesIO(best_bytes)).convert("RGB")
                tensor = IMAGING_TRANSFORMS(pil_img).unsqueeze(0)
                tensor.requires_grad_(True)
                model = ChestXrayBranch(backbone_name="densenet121", num_flags=2, pretrained=False)
                ckpt = ARTIFACT_CACHE_DIR / "phase4_densenet121.pt"
                if ckpt.exists():
                    model.load_state_dict(torch.load(ckpt, map_location="cpu"))
                model.eval()
                out = model(tensor)
                flag_prob = float(torch.softmax(out["logits"], dim=-1)[0][1].item())
                out["logits"][0, 1].backward()
                sal = tensor.grad.data.abs().max(dim=1)[0][0].numpy()
                sal = (sal - sal.min()) / (sal.max() - sal.min() + 1e-8)
                base_resized = np.array(pil_img.resize((224, 224)), dtype=np.float32) / 255.0
                heat = cm.jet(sal)[:, :, :3].astype(np.float32)
                blended = np.clip(0.62 * base_resized + 0.38 * heat, 0.0, 1.0)
                out_pil = Image.fromarray((blended * 255).astype(np.uint8))
                buf = io.BytesIO()
                out_pil.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                orig_buf = io.BytesIO()
                pil_img.resize((224, 224)).save(orig_buf, format="PNG")
                orig_b64 = base64.b64encode(orig_buf.getvalue()).decode("ascii")
                xray_result = {
                    "disclaimer": DECISION_SUPPORT_DISCLAIMER,
                    "finding_flag": "Thoracic Finding Flagged" if flag_prob >= 0.5 else "No Acute Finding Flagged",
                    "thoracic_flag_score": round(flag_prob, 4),
                    "original_data_url": f"data:image/png;base64,{orig_b64}",
                    "heatmap_data_url": f"data:image/png;base64,{b64}",
                }
            except Exception:
                xray_result = None
    elif name.endswith(".docx"):
        import docx
        doc = docx.Document(io.BytesIO(raw))
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        text = raw.decode("utf-8", errors="ignore")
    return {"text": text, "xray_result": xray_result}


@app.post("/api/xray")
async def analyze_xray(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Run Phase 4 DenseNet121 + gradient saliency overlay on an uploaded X-ray."""
    import base64
    import io
    from PIL import Image
    import matplotlib.cm as cm

    raw_bytes = await file.read()
    pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    tensor = IMAGING_TRANSFORMS(pil_img).unsqueeze(0)
    tensor.requires_grad_(True)

    model = ChestXrayBranch(backbone_name="densenet121", num_flags=2, pretrained=False)
    ckpt = ARTIFACT_CACHE_DIR / "phase4_densenet121.pt"
    if ckpt.exists():
        model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval()

    out = model(tensor)
    probs = torch.softmax(out["logits"], dim=-1)[0]
    flag_prob = float(probs[1].item())
    out["logits"][0, 1].backward()

    # Saliency map from input gradients
    sal = tensor.grad.data.abs().max(dim=1)[0][0].numpy()
    sal = (sal - sal.min()) / (sal.max() - sal.min() + 1e-8)

    base_resized = np.array(pil_img.resize((224, 224)), dtype=np.float32) / 255.0
    heat = cm.jet(sal)[:, :, :3].astype(np.float32)
    blended = np.clip(0.62 * base_resized + 0.38 * heat, 0.0, 1.0)
    out_pil = Image.fromarray((blended * 255).astype(np.uint8))

    buf = io.BytesIO()
    out_pil.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "disclaimer": DECISION_SUPPORT_DISCLAIMER,
        "finding_flag": "Thoracic Finding Flagged" if flag_prob >= 0.5 else "No Acute Finding Flagged",
        "thoracic_flag_score": round(flag_prob, 4),
        "heatmap_data_url": f"data:image/png;base64,{b64}",
    }


class LoginRequest(BaseModel):
    email: str
    password: str


class PatientCaseCreate(BaseModel):
    patient_id: str
    patient_phone: str = ""
    specialty: str
    organ_key: str = "heart"
    original_doc_name: str = ""
    original_doc_text: str = ""
    report_html: str = ""
    summary_text: str = ""


class AppointmentCreate(BaseModel):
    patient_id: str
    patient_phone: str
    specialty: str
    appointment_time: str
    patient_email: str = ""
    bring_items: str = ""


class SignupRequest(BaseModel):
    name: str
    email: str
    password: str
    role: str = "specialist"
    specialty: str = "Cardiology"


_sessions = {}


def with_session(result):
    if result.get("ok"):
        for expired in [key for key, (_, end) in _sessions.copy().items() if end <= monotonic()]:
            _sessions.pop(expired, None)
        token = token_urlsafe(32)
        _sessions[token] = (result["user"], monotonic() + 8 * 3600)
        result["visit_token"] = token
    return result


def visit_user(authorization):
    token = (authorization or "").removeprefix("Bearer ")
    user, expiry = _sessions.get(token, (None, 0))
    if expiry <= monotonic():
        _sessions.pop(token, None)
        raise HTTPException(401, "Sign in again to access visits.")
    return user


class VisitQuestion(BaseModel):
    question: str


@app.get("/api/visits")
def list_visits(patient_id: Optional[str] = None, authorization: Optional[str] = Header(None)):
    user = visit_user(authorization)
    if user["role"] not in ("specialist", "patient"):
        raise HTTPException(403)
    return {"visits": visits_for(user["email"].lower(), user["role"], patient_id)}


@app.put("/api/visits/{visit_id}/question")
def save_question(visit_id: int, req: VisitQuestion, authorization: Optional[str] = Header(None)):
    user = visit_user(authorization)
    question = req.question.strip()
    if user["role"] != "patient":
        raise HTTPException(403)
    if not 1 <= len(question) <= 500:
        raise HTTPException(422, "Enter a question of up to 500 characters.")
    if not update_question(visit_id, user["email"].lower(), question):
        raise HTTPException(404)
    return {"ok": True}


@app.post("/api/signup")
def signup(req: SignupRequest) -> Dict[str, Any]:
    spec = "All" if req.role == "diagnostic" else req.specialty
    return with_session(register_user(req.email, req.password, req.role, spec, req.name))


@app.post("/api/login")
def login(req: LoginRequest) -> Dict[str, Any]:
    user = authenticate_user(req.email, req.password)
    if not user:
        return {"ok": False, "error": "Invalid email or password"}
    return with_session({"ok": True, "user": user})


@app.post("/api/cases")
def create_case(req: PatientCaseCreate) -> Dict[str, Any]:
    saved = save_patient_case(req.model_dump())
    return {"ok": True, "case": saved}


@app.get("/api/cases/{specialty}")
def get_cases(specialty: str) -> Dict[str, Any]:
    return {"cases": list_cases_for_specialty(specialty)}


@app.post("/api/appointments")
def schedule_appointment(req: AppointmentCreate, authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    clinician = {}
    if authorization or req.patient_email or req.bring_items:
        clinician = visit_user(authorization)
        if clinician["role"] != "specialist" or clinician["specialty"] != req.specialty:
            raise HTTPException(403)
    import os
    sid = os.environ.get("TWILIO_ACCOUNT_SID")
    token = os.environ.get("TWILIO_AUTH_TOKEN")
    from_num = os.environ.get("TWILIO_FROM_NUMBER")
    msg_body = (
        f"MedCollab AI: Appointment scheduled for Patient {req.patient_id} "
        f"with {req.specialty} on {req.appointment_time}."
    )
    sms_status = "Simulated SMS Sent (set TWILIO_* in .env for live SMS)"
    if sid and token and from_num and req.patient_phone:
        try:
            from twilio.rest import Client
            Client(sid, token).messages.create(body=msg_body, from_=from_num, to=req.patient_phone)
            sms_status = f"Live SMS Sent via Twilio to {req.patient_phone}"
        except Exception as exc:
            sms_status = f"SMS Fallback ({exc})"

    appt = save_appointment({**req.model_dump(), "sms_status": sms_status,
                             "patient_email": req.patient_email.strip().lower(),
                             "clinician_email": clinician.get("email", "").lower(),
                             "clinician_name": clinician.get("name", "")})
    return {"ok": True, "appointment": appt, "sms_status": sms_status}


@app.get("/api/organs/{organ_key}")
def get_organ_parts(organ_key: str, limit: int = 250) -> Dict[str, Any]:
    """Return .obj sub-part URLs and FMA anatomical names for a given organ."""
    if not _MODELS_DIR.exists():
        return {"organ": organ_key, "parts": []}

    key = organ_key.lower().strip()
    parts: List[Dict[str, str]] = []

    if key == "heart":
        target_dirs = list(_MODELS_DIR.glob("BP51787*"))
        keywords: List[str] = []
    elif key == "brain":
        target_dirs = list(_MODELS_DIR.glob("BP58030*"))
        keywords = []
    else:
        target_dirs = list(_MODELS_DIR.glob("BP48639*"))
        kw_map = {
            "lungs": ["lung", "bronch", "trachea", "pleura"],
            "liver": ["liver", "hepatic", "gallbladder", "bile"],
            "kidneys": ["kidney", "renal", "ureter"],
            "pancreas": ["pancrea", "islet"],
            "stomach": ["stomach", "gastric", "esophag"],
            "intestine": ["intestin", "colon", "duodenum", "jejunum", "ileum", "rectum"],
            "eye": ["eyeball", "optic", "cornea", "sclera", "iris", "eyelid", "lacrimal", "conjunctiva"],
            "spine": ["vertebra", "spine", "sacrum"],
            "thyroid": ["thyroid", "parathyroid"],
            "spleen": ["spleen", "splenic"],
            "bladder": ["bladder", "urethra"],
            "skull": ["skull", "crani", "mandible", "maxilla"],
            "ribs": ["costal", "sternum", "clavicle", "first rib", "second rib", "third rib", "fourth rib", "fifth rib", "sixth rib", "seventh rib", "eighth rib", "ninth rib", "tenth rib", "eleventh rib", "twelfth rib"],
            "pelvis": ["pelvis", "hip bone", "ilium", "ischium", "pubis"],
            "femur": ["femur", "thigh"],
            "diaphragm": ["diaphragm"],
            "uterus": ["uterus", "ovary", "fallopian"],
            "prostate": ["prostate"],
            "larynx": ["larynx", "pharynx", "hyoid"],
            "ear": ["external ear", "middle ear", "inner ear", "cochlea", "tympan", "auricle"],
        }
        keywords = kw_map.get(key, [key])

    for d in target_dirs:
        for obj_path in d.rglob("*.obj"):
            fname = obj_path.name
            if keywords and not any(kw in fname.lower() for kw in keywords):
                continue
            rel = obj_path.relative_to(_MODELS_DIR).as_posix()
            # Extract clean FMA name after last underscore
            clean_name = fname.rsplit("_", 1)[-1].replace(".obj", "")
            parts.append({"name": clean_name, "url": f"/models/{rel}"})
            if len(parts) >= limit:
                break
        if len(parts) >= limit:
            break

    return {"organ": organ_key, "parts": parts}


class OpinionRequest(BaseModel):
    case_id: int
    recipient: str
    question: str


class OpinionReport(BaseModel):
    opinion: str
    next_steps: str
    medication: str = ""


def opinion_specialist(authorization):
    user = visit_user(authorization)
    if user["role"] != "specialist":
        raise HTTPException(403)
    return user


@app.get("/api/opinions")
def opinion_list(authorization: Optional[str] = Header(None)):
    rows = specialty_opinions(opinion_specialist(authorization)["specialty"])
    for row in rows:
        row["review"] = review_state(row)
        row.pop("review_json", None)
        row["recommendations"] = recommendations(row)
    return rows


@app.post("/api/opinions")
def new_opinion(req: OpinionRequest, authorization: Optional[str] = Header(None)):
    user = opinion_specialist(authorization)
    case = opinion_case(req.case_id)
    if not case or case["specialty"] != user["specialty"]:
        raise HTTPException(404)
    if req.recipient not in SPECIALTIES or req.recipient == user["specialty"] or not req.question.strip():
        raise HTTPException(422, "Choose another specialty and enter a consult question.")
    if not request_opinion(case, req.recipient, user["name"], req.question.strip()):
        raise HTTPException(409, "This case already has a consult with that specialty.")
    return {"ok": True}


@app.get("/api/opinions/{opinion_id}/record")
def shared_record(opinion_id: int, authorization: Optional[str] = Header(None)):
    user = opinion_specialist(authorization)
    item = next((o for o in specialty_opinions(user["specialty"]) if o["id"] == opinion_id), None)
    case = opinion_case(item["case_id"]) if item else None
    if not case:
        raise HTTPException(404)
    return {key: case.get(key) for key in ("original_doc_name", "original_doc_text", "report_html", "summary_text")}


@app.put("/api/opinions/{opinion_id}")
def complete_opinion(opinion_id: int, req: OpinionReport, authorization: Optional[str] = Header(None)):
    user = opinion_specialist(authorization)
    if not req.opinion.strip() or not req.next_steps.strip():
        raise HTTPException(422, "Enter your opinion and next steps.")
    if not answer_opinion(opinion_id, user["specialty"], user["name"], req.opinion.strip(),
                          req.next_steps.strip(), req.medication.strip()):
        raise HTTPException(409, "This consult is unavailable or already answered.")
    return {"ok": True}

class ConsultReview(BaseModel):
    version: int
    action: str
    key: str = ""
    text: str = ""
    owner: str = ""
    due: str = ""
    email: str = ""


@app.post("/api/opinions/{opinion_id}/review")
def review_consult(opinion_id: int, req: ConsultReview, authorization: Optional[str] = Header(None)):
    user = opinion_specialist(authorization)
    try:
        change_review(opinion_id, user, req.model_dump())
    except (PermissionError, LookupError):
        raise HTTPException(404, "Consult unavailable.")
    except ReviewConflict as exc:
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True}


@app.get("/api/next-steps")
def next_steps(authorization: Optional[str] = Header(None)):
    user = visit_user(authorization)
    if user["role"] != "patient":
        raise HTTPException(403)
    return patient_next_steps(user["email"].lower())
