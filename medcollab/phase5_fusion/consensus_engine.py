"""
Explainable Consensus Engine for Phase 5.

[DECISION SUPPORT + EXPLANATION ONLY]
Detects agreement and disagreement across specialist/branch probability distributions
(e.g., Structured EHR vs. Clinical NLP vs. ECG vs. Imaging).
Never uses a simple average; explicitly flags high-disagreement cases for
multi-disciplinary clinician review.
"""

from typing import Any, Dict, List
import numpy as np
from scipy.spatial.distance import jensenshannon

from medcollab.config import SPECIALTIES
from medcollab.utils.framing import wrap_decision_support_response


def evaluate_specialist_consensus(
    branch_probs: Dict[str, List[float]],
    disagreement_threshold: float = 0.25,
) -> Dict[str, Any]:
    """
    Compare specialty probability distributions across active branches.
    Uses Jensen-Shannon divergence to measure pairwise disagreement.
    """
    branch_names = list(branch_probs.keys())
    if len(branch_names) < 2:
        return wrap_decision_support_response({
            "consensus_status": "INSUFFICIENT_BRANCHES",
            "message": "At least 2 active branches are required for consensus analysis.",
            "top_pick_per_branch": {
                b: SPECIALTIES[int(np.argmax(p))] for b, p in branch_probs.items()
            },
        })

    top_picks = {b: SPECIALTIES[int(np.argmax(p))] for b, p in branch_probs.items()}
    unique_picks = set(top_picks.values())

    pairwise_jsd: List[Dict[str, Any]] = []
    jsd_values: List[float] = []
    for i in range(len(branch_names)):
        for j in range(i + 1, len(branch_names)):
            b1, b2 = branch_names[i], branch_names[j]
            p1 = np.asarray(branch_probs[b1], dtype=np.float64) + 1e-8
            p2 = np.asarray(branch_probs[b2], dtype=np.float64) + 1e-8
            p1 /= p1.sum()
            p2 /= p2.sum()
            jsd = float(jensenshannon(p1, p2) ** 2)
            jsd_values.append(jsd)
            pairwise_jsd.append({
                "pair": f"{b1} vs {b2}",
                "js_divergence": round(jsd, 4),
            })

    mean_jsd = float(np.mean(jsd_values))
    high_disagreement = mean_jsd >= disagreement_threshold or len(unique_picks) > 1

    return wrap_decision_support_response({
        "consensus_status": "DISAGREEMENT_FLAGGED" if high_disagreement else "ALIGNED",
        "mean_js_divergence": round(mean_jsd, 4),
        "top_pick_per_branch": top_picks,
        "pairwise_divergence": pairwise_jsd,
        "collaboration_recommendation": (
            "Multi-specialty case conference suggested due to cross-modality divergence."
            if high_disagreement
            else f"Modalities align on {next(iter(unique_picks))} as primary consult."
        ),
    })

