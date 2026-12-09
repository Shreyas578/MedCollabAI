"""
RAG + LLM Layer for Phase 5.

[EXPLANATION ONLY]
The LLM is NEVER the source of a prediction or diagnosis. It only synthesizes
natural-language explanations over already-computed model outputs, consensus flags,
retrieved similar cases, and live PubMed abstracts.
"""

import os
from typing import Any, Dict, List


def build_rag_prompt(
    consensus_output: Dict[str, Any],
    missing_info_output: Dict[str, Any],
    similar_cases: List[Dict[str, Any]],
    pubmed_articles: List[Dict[str, str]],
) -> str:
    """Construct a grounded prompt from computed outputs and retrieved evidence."""
    return (
        "You are a clinical decision-support summarization assistant. "
        "Do NOT state a diagnosis as fact. Frame all points as suggestions for the clinician.\n\n"
        f"1. Consensus & Specialty Rankings:\n{consensus_output}\n\n"
        f"2. Missing Information Flags:\n{missing_info_output}\n\n"
        f"3. Retrieved Similar Cases:\n{similar_cases}\n\n"
        f"4. Retrieved PubMed Evidence:\n{pubmed_articles}\n\n"
        "Provide a concise 3-5 bullet summary for the treating clinician highlighting "
        "specialty alignment/disagreement, missing workup items, and relevant literature."
    )


def generate_explanation(
    consensus_output: Dict[str, Any],
    missing_info_output: Dict[str, Any],
    similar_cases: List[Dict[str, Any]],
    pubmed_articles: List[Dict[str, str]],
    model: str = "gpt-4o-mini",
) -> str:
    """
    [EXPLANATION ONLY]
    Call an OpenAI-compatible LLM API if OPENAI_API_KEY is set; otherwise return a
    deterministic structured summary so the pipeline runs cleanly without an API key.
    """
    prompt = build_rag_prompt(
        consensus_output, missing_info_output, similar_cases, pubmed_articles
    )
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return (
            "[EXPLANATION ONLY — Deterministic Fallback (set OPENAI_API_KEY for LLM synthesis)]\n"
            f"- Consensus Status: {consensus_output.get('consensus_status')}\n"
            f"- Recommendation: {consensus_output.get('collaboration_recommendation')}\n"
            f"- Missing Fields Flagged: {missing_info_output.get('missing_fields', [])}\n"
            f"- Similar Cases Retrieved: {len(similar_cases)}\n"
            f"- PubMed Abstracts Retrieved: {len(pubmed_articles)}"
        )

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    return resp.choices[0].message.content or ""

