"""
Runnable Phase 2 Training & Evaluation Script.

Usage:
    python -m medcollab.phase2_nlp.train_phase2
"""

import json
import torch

from medcollab.config import ARTIFACT_CACHE_DIR, SPECIALTIES
from medcollab.phase2_nlp.mtsamples_loader import load_mtsamples
from medcollab.phase2_nlp.pubmed_stream import fetch_pubmed_abstracts
from medcollab.phase2_nlp.text_model import train_and_evaluate_text_branch
from medcollab.utils.plots import (
    save_3d_gradient_surface,
    save_attention_heatmap,
    save_confusion_matrix,
    save_training_curves,
)


def main() -> None:
    print("=== Phase 2: Clinical NLP Branch (MTSamples + ClinicalBERT + PubMed) ===")
    texts, labels, report = load_mtsamples(max_samples=1000)
    print("\n[MTSamples Data Report]")
    print(json.dumps(report, indent=2))

    result = train_and_evaluate_text_branch(texts, labels, epochs=3, batch_size=4)
    print("\n[Held-Out Evaluation Metrics]")
    print(json.dumps({
        "held_out_accuracy": result["held_out_accuracy"],
        "held_out_macro_f1": result["held_out_macro_f1"],
        "train_samples": result["train_samples"],
        "test_samples": result["test_samples"],
    }, indent=2))

    save_training_curves(result["epoch_losses"], result["epoch_accs"], "Phase2_ClinicalNLP")
    save_confusion_matrix(result["y_true"], result["y_pred"], SPECIALTIES, "Phase2_ClinicalNLP")
    save_3d_gradient_surface(result["epoch_losses"][-1], result["last_grad_norm"], "Phase2_ClinicalNLP")

    # Transformer attention visualization on a sample clinical note
    sample_text = texts[0] if texts else "Patient presents with exertional chest pain and dyspnea."
    enc = result["tokenizer"](sample_text, truncation=True, max_length=64, return_tensors="pt")
    device = next(result["model"].parameters()).device
    result["model"].eval()
    with torch.no_grad():
        attn_out = result["model"](
            enc["input_ids"].to(device),
            enc["attention_mask"].to(device),
            output_attentions=True,
        )
    # Last layer, mean across heads, [CLS] row (index 0)
    cls_attn = attn_out["attentions"][-1][0].mean(dim=0)[0].cpu().tolist()
    tokens = result["tokenizer"].convert_ids_to_tokens(enc["input_ids"][0])
    save_attention_heatmap(tokens, cls_attn, "Phase2_ClinicalNLP")

    out_path = ARTIFACT_CACHE_DIR / "phase2_clinicalbert.pt"
    torch.save(result["model"].state_dict(), out_path)
    print(f"\nSaved Phase 2 model weights to: {out_path}")

    print("\n[Sample Live PubMed Stream Check]")
    articles = fetch_pubmed_abstracts("acute coronary syndrome troponin", max_results=2)
    print(json.dumps(articles, indent=2))


if __name__ == "__main__":
    main()

