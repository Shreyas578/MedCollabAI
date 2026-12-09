"""
Utilities for enforcing decision-support framing (never autonomous diagnosis).
"""

from typing import Any, Dict, List
from medcollab.config import DECISION_SUPPORT_DISCLAIMER


def format_specialty_ranking(
    scores: List[float],
    specialty_names: List[str],
    top_k: int = 3,
) -> List[Dict[str, Any]]:
    """
    Format raw model probabilities into ranked specialty suggestions.

    [DECISION SUPPORT OUTPUT] — Returns ranked suggestions with confidence scores,
    never a definitive diagnosis.
    """
    paired = sorted(
        zip(specialty_names, scores),
        key=lambda x: x[1],
        reverse=True,
    )
    return [
        {
            "rank": idx + 1,
            "suggested_specialty": name,
            "support_score": round(float(score), 4),
            "framing": "Suggested specialty consult for clinician consideration",
        }
        for idx, (name, score) in enumerate(paired[:top_k])
    ]


def wrap_decision_support_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Attach mandatory non-diagnostic disclaimer to any structured output."""
    return {
        "disclaimer": DECISION_SUPPORT_DISCLAIMER,
        **payload,
    }

