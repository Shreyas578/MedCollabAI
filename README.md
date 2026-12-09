# MedCollab AI — Multi-Specialty Clinical Decision Support Prototype

> **DECISION SUPPORT ONLY:** This platform is a clinical decision-support prototype, not an autonomous diagnostic system. All outputs are framed as flags, specialty rankings, and explainable suggestions for clinician review.

## Setup
```bash
pip install -r requirements.txt
```

## Data Sources: Streaming vs. Local Installation

### Streamed / On-Demand API (No Bulk Download Required)
1. **UCI Heart Disease (id=45) & UCI Diabetes 130-US Hospitals (id=296)** — Fetched on-demand via `ucimlrepo.fetch_ucirepo(...)` in Phase 1.
2. **MTSamples** — Streamed via Hugging Face `datasets.load_dataset(..., streaming=True)` in Phase 2.
3. **PubMed Abstracts** — Streamed live per query via NCBI Entrez (`esearch`/`efetch`) in Phase 2 & Phase 5.
4. **PTB-XL & MIT-BIH ECG** — Streamed directly from PhysioNet's remote PNDB path via `wfdb.rdrecord(..., pn_dir=...)` in Phase 3.
5. **NIH ChestX-ray14** — Streamed via Hugging Face `datasets.load_dataset(..., streaming=True)` in Phase 4.

### Cannot Be Streamed (Install/Download Locally if Used)
1. **Synthea Synthetic EHR** — Synthea is a local Java/CLI generator (or pre-generated CSV/FHIR export). If you want Synthea records in Phase 1, generate or download a Synthea CSV export (`patients.csv`, etc.) and pass `synthea_dir` to `build_structured_dataset(synthea_dir=...)`.
2. **CheXpert / Kaggle Chest X-Ray Pneumonia (Phase 4 Fallback)** — If you use the local fallback instead of the Hugging Face ChestX-ray14 stream, download the dataset locally and pass its path to `load_local_pneumonia_subset(...)`.

## Running Each Phase
- **Phase 1 (Structured EHR + Missing-Info + XGBoost + SHAP):** `python -m medcollab.phase1_structured.train_phase1`
- **Phase 2 (ClinicalBERT on MTSamples + PubMed Stream):** `python -m medcollab.phase2_nlp.train_phase2`
- **Phase 3 (1D-ResNet on Streamed ECG):** `python -m medcollab.phase3_ecg.train_phase3`
- **Phase 4 (Pretrained DenseNet121 on Streamed ChestX-ray14):** `python -m medcollab.phase4_imaging.train_phase4`
- **Phase 5 (Multimodal Fusion + Consensus + FAISS + RAG/LLM):** `python -m medcollab.phase5_fusion.run_phase5`

