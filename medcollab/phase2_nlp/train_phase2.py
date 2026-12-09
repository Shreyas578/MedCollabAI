"""
Runnable Phase 2 Training & Evaluation Script.

Usage:
    python -m medcollab.phase2_nlp.train_phase2
"""

import json
import torch

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase2_nlp.mtsamples_loader import load_mtsamples
from medcollab.phase2_nlp.pubmed_stream import fetch_pubmed_abstracts
from medcollab.phase2_nlp.text_model import train_and_evaluate_text_branch


def main() -> None:
    print("=== Phase 2: Clinical NLP Branch (MTSamples + ClinicalBERT + PubMed) ===")
    texts, labels, report = load_mtsamples(max_samples=1000)
    print("\n[MTSamples Data Report]")
    print(json.dumps(report, indent=2))

    result = train_and_evaluate_text_branch(texts, labels, epochs=2)
    print("\n[Held-Out Evaluation Metrics]")
    print(json.dumps({
        "held_out_accuracy": result["held_out_accuracy"],
        "held_out_macro_f1": result["held_out_macro_f1"],
        "train_samples": result["train_samples"],
        "test_samples": result["test_samples"],
    }, indent=2))

    out_path = ARTIFACT_CACHE_DIR / "phase2_clinicalbert.pt"
    torch.save(result["model"].state_dict(), out_path)
    print(f"\nSaved Phase 2 model weights to: {out_path}")

    print("\n[Sample Live PubMed Stream Check]")
    articles = fetch_pubmed_abstracts("acute coronary syndrome troponin", max_results=2)
    print(json.dumps(articles, indent=2))


if __name__ == "__main__":
    main()

