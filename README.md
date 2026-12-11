# MedCollab AI — Intelligent Multi-Specialty Clinical Collaboration and Decision Support Platform

> **DECISION SUPPORT ONLY:** MedCollab AI is a clinical decision-support prototype, **not** an autonomous diagnostic system. All outputs are framed as statistical flags, specialty rankings, and explainable suggestions for clinician review. The treating clinician remains the final decision-maker.

---

## 1. System Architecture

```mermaid
flowchart TD
    A[Patient Intake: Vitals/Labs, PDF/DOCX/TXT Report, ECG, X-Ray] --> B1[Phase 1: XGBoost + Missing-Info + SHAP]
    A --> B2[Phase 2: Bio_ClinicalBERT + Attention]
    A --> B3[Phase 3: 1D-ResNet on Streamed MIT-BIH ECG]
    A --> B4[Phase 4: Pretrained DenseNet121 + Saliency]

    B1 --> F[Phase 5: Gated Multimodal Fusion 256-d]
    B2 --> F
    B3 --> F
    B4 --> F

    F --> H1[Specialty Ranker]
    F --> H2[Missing-Info Detector]
    F --> H3[FAISS Similar-Case Retrieval]

    B1 & B2 & B3 & B4 --> C[Explainable Consensus Engine: JSD Divergence]
    H3 & C --> R[RAG + Groq LLM Synthesis + Live PubMed]
    R --> UI[React + Three.js 3D Workstation & Exportable Report]
    UI --> DB[(MySQL: users, patient_cases, appointments)]
    DB --> SMS[Twilio Appointment SMS]
```

---

## 2. Complete Working Features

### Multimodal ML/DL Pipeline (Phases 1–5)
- **Phase 1 — Structured EHR (`medcollab/phase1_structured/`):**
  - Loads **UCI Heart Disease (`id=45`)**, **UCI Diabetes 130-US (`id=296`)**, and local **Synthea CSVs** (`D:\Projects\MedCollabAI\synthea`).
  - **Missing-Info Detector:** Computes record completeness (%) and flags missing critical labs/vitals.
  - **XGBoost Specialty Ranker + SHAP:** Ranks specialties with per-feature SHAP attributions.
- **Phase 2 — Clinical NLP (`medcollab/phase2_nlp/`):**
  - Streams **MTSamples** via Hugging Face (`streaming=True`) and fine-tunes **`Bio_ClinicalBERT`**.
  - **Transformer Attention Visualization:** Generates `[CLS]`-to-token attention heatmaps.
  - **Live PubMed Grounding:** Streams abstracts per query via NCBI Entrez (`esearch`/`efetch`).
- **Phase 3 — 12-Lead ECG (`medcollab/phase3_ecg/`):**
  - Streams **48 MIT-BIH records** (2,400 ECG windows) with real cardiologist `atr` annotations via `wfdb`.
  - Custom **1D-ResNet** producing 128-d ECG embeddings and rhythm-flag logits.
  - Live **ECG Lead-I Waveform** rendered on the dashboard and exported reports.
- **Phase 4 — Medical Imaging (`medcollab/phase4_imaging/`):**
  - Streams **Chest X-Ray** datasets via Hugging Face (`streaming=True`, shuffled) and fine-tunes pretrained **`DenseNet121`** (`timm`).
  - **Gradient Saliency Heatmap:** Highlights affected thoracic regions on uploaded/extracted X-rays (side-by-side Original + Saliency in the report).
- **Phase 5 — Fusion, Consensus, Retrieval & RAG (`medcollab/phase5_fusion/`):**
  - **Gated Multimodal Fusion** into a shared 256-d patient representation.
  - **Explainable Consensus Engine:** Uses **Jensen-Shannon Divergence (JSD)** across branches to detect agreement vs. `DISAGREEMENT_FLAGGED` (never a simple average).
  - **FAISS Similar-Case Retrieval** (`IndexFlatIP`) over fused embeddings.
  - **RAG + Groq LLM (`llama-3.1-8b-instant` / auto-selected chat model):** Synthesizes Differential Considerations, Cross-Modality Consensus, Precautions, and Therapeutic Classes for clinician review.

### Interactive Clinical Workstation & Collaboration (`frontend/` + `medcollab/api/server.py`)
- **Role-Based Authentication (Sign Up & Sign In)** backed by **MySQL (`medcollab_db`)** with Diagnostic Doctor, Specialist (24 specialties), and Patient roles.
- **Smart Report Upload (`.pdf`, `.docx`, `.txt`, `.json`):** Automatically extracts clinical text, vitals/age, and **embedded X-ray/CT images** from PDFs and runs Phase 4 Saliency automatically.
- **360° 3D Anatomical Organ & Sub-Part Inspector
3d Models : https://lifesciencedb.jp/bp3d/ 
(`Organ3DViewer.jsx`):**
  - Indexes **3,579 real FMA `.obj` meshes** across **22 organs** (Heart, Lungs, Brain, Liver, Kidneys, Pancreas, Stomach, Intestines, Thyroid, Spleen, Bladder, Eye, Spine, Skull, Ribcage, Pelvis, Femur, Diaphragm, Uterus, Prostate, Larynx, Ear).
  - Realistic anatomical sub-part coloring (arteries red, veins blue, nerves yellow, bone ivory, natural tissue colors).
  - Camera presets (`Front`, `Top`, `Side`, `Iso`), live **Opacity** slider, **3D Themes**, **hover tooltips**, and **click-to-isolate** sub-part SHAP inspection.
- **Exportable Specialist Report (Print / Save PDF):** Includes 3 labeled 3D snapshots (Front, Isometric, and **Isolated Affected Sub-Parts** with exact FMA names), ECG waveform, Original + Saliency X-Ray, Specialty Donut & Bar charts, SHAP bars, JSD divergence chart, and Groq clinical brief.
- **Specialist Dashboard & Twilio SMS:** Diagnostic Doctor sends cases (with original doc + generated HTML report) to the Specialist's dashboard; Specialist reviews Patient ID cards and schedules appointments with **Twilio SMS** notifications.

---

## 3. Data Sources: Streaming vs. Local

- **Streamed / On-Demand API:** UCI Heart Disease & Diabetes (`ucimlrepo`), MTSamples (HF `streaming=True`), PubMed (NCBI Entrez), MIT-BIH / PTB-XL ECG (`wfdb`), Chest X-Ray (HF `streaming=True`).
- **Local:** Synthea CSV export in `D:\Projects\MedCollabAI\synthea\` and 3D FMA `.obj` meshes in `D:\Projects\MedCollabAI\frontend\models\`.

---

## 4. Setup & Running

### 1. Environment & Dependencies
```bash
pip install -r requirements.txt
```
Configure `.env` (see `.env.example`): `GROQ_API_KEY`, `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`.

### 2. Train All 5 Phases
```bash
python -m medcollab.phase1_structured.train_phase1
python -m medcollab.phase2_nlp.train_phase2
python -m medcollab.phase3_ecg.train_phase3
python -m medcollab.phase4_imaging.train_phase4
python -m medcollab.phase5_fusion.run_phase5
```

### 3. Start Backend & Frontend
```bash
# Terminal 1 (Backend)
uvicorn medcollab.api.server:app --port 8000

# Terminal 2 (Frontend)
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173**.

---

## 5. Guide for IEEE Research Paper Preparation

All artifacts needed for an **IEEE conference/journal paper** are already generated by the codebase:
- **Section I (Introduction & Problem Statement):** Multi-specialty consultation delays, missing-information risks, and non-autonomous decision-support framing.
- **Section II (Related Work / Literature):** Cite Johnson et al. (MIMIC/PhysioNet), Lee et al. (BioBERT), Huang et al. (ClinicalBERT), Chen & Guestrin (XGBoost), Wagner et al. (PTB-XL), Lewis et al. (RAG), Lundberg & Lee (SHAP).
- **Section III (System Architecture & Methodology):** Use the Mermaid diagram above; describe the 4-branch encoders (XGBoost, `Bio_ClinicalBERT`, 1D-ResNet, `DenseNet121`), Gated 256-d Fusion, JSD Consensus Engine, and FAISS + RAG.
- **Section IV (Experimental Results & Figures):** Include the auto-generated plots from `artifacts_cache/plots/`:
  - `*_loss_accuracy.png` (Training Loss & Accuracy curves for Phases 1–4)
  - `*_confusion_matrix.png` (Held-out Confusion Matrices)
  - `*_3d_gradient_slope.png` (3D Loss/Gradient Surface plots)
  - `phase2_clinicalnlp_attention.png` (Transformer `[CLS]` Attention Visualization)
  - Held-out metrics printed by each `train_phase*.py` script (Accuracy, Macro-F1, Macro-AUROC).
- **Section V (Clinical Safety & Conclusion):** Emphasize non-diagnostic framing, missing-info gating, and multi-specialty consensus.
