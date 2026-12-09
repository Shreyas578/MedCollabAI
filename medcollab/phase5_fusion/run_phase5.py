"""
Runnable Phase 5 End-to-End Fusion, Consensus, Retrieval & RAG Demo.

Usage:
    python -m medcollab.phase5_fusion.run_phase5
"""

import json
import numpy as np
import torch

from medcollab.config import EMBEDDING_DIMS, SPECIALTIES
from medcollab.phase2_nlp.pubmed_stream import fetch_pubmed_abstracts
from medcollab.phase5_fusion.case_retrieval import SimilarCaseRetriever
from medcollab.phase5_fusion.consensus_engine import evaluate_specialist_consensus
from medcollab.phase5_fusion.fusion_model import MultimodalFusionNet
from medcollab.phase5_fusion.rag_llm import generate_explanation


def main() -> None:
    print("=== Phase 5: Multimodal Fusion + Consensus + FAISS + RAG ===")
    fusion = MultimodalFusionNet()
    fusion.eval()

    # Simulated branch embeddings for a single patient (replace with Phase 1-4 outputs)
    with torch.no_grad():
        out = fusion(
            structured_emb=torch.randn(1, EMBEDDING_DIMS["structured"]),
            text_emb=torch.randn(1, EMBEDDING_DIMS["text"]),
            ecg_emb=torch.randn(1, EMBEDDING_DIMS["ecg"]),
            imaging_emb=torch.randn(1, EMBEDDING_DIMS["imaging"]),
        )
    fused_vec = out["fused_embedding"].numpy()[0]

    # Consensus across branches
    branch_probs = {
        "structured_ehr": [0.65, 0.10, 0.10, 0.05, 0.05, 0.03, 0.02],
        "clinical_nlp": [0.20, 0.55, 0.05, 0.10, 0.05, 0.03, 0.02],
        "ecg_1d_resnet": [0.75, 0.05, 0.02, 0.05, 0.10, 0.02, 0.01],
    }
    consensus = evaluate_specialist_consensus(branch_probs)
    print("\n[Explainable Consensus Output]")
    print(json.dumps(consensus, indent=2))

    # FAISS Similar-Case Retrieval
    retriever = SimilarCaseRetriever(embedding_dim=256)
    dummy_db = np.random.randn(10, 256).astype(np.float32)
    dummy_meta = [{"case_id": f"CASE-{i:03d}", "primary_consult": SPECIALTIES[i % len(SPECIALTIES)]} for i in range(10)]
    retriever.add_cases(dummy_db, dummy_meta)
    similar = retriever.search(fused_vec, top_k=3)

    # Live PubMed Evidence
    try:
        pubmed = fetch_pubmed_abstracts("chest pain dyspnea cardiology pulmonology", max_results=2)
    except Exception:
        pubmed = []

    explanation = generate_explanation(
        consensus_output=consensus,
        missing_info_output={"missing_fields": ["hba1c", "troponin"]},
        similar_cases=similar,
        pubmed_articles=pubmed,
    )
    print("\n[RAG + LLM Explanation Output]")
    print(explanation)


if __name__ == "__main__":
    main()

