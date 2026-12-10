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
        "Provide a structured clinical decision-support brief for the treating specialist with:\n"
        "1. Differential Considerations (possible conditions to evaluate/rule out, framed as suggestions).\n"
        "2. Cross-Modality Consensus & Key Drivers.\n"
        "3. Recommended Precautions & Follow-up Workup.\n"
        "4. Therapeutic / Medication Classes for Clinician Consideration (never autonomous prescriptions)."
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
    from dotenv import load_dotenv
    from medcollab.config import PROJECT_ROOT
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    groq_key = os.environ.get("GROQ_API_KEY")
    api_key = os.environ.get("OPENAI_API_KEY")
    if groq_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")
            avail = [
                m.id for m in client.models.list().data
                if not any(bad in m.id.lower() for bad in ("whisper", "guard", "tts", "vision", "orpheus", "canopylabs"))
            ]
            # Sort so llama/mixtral/gemma/qwen chat models are tried first
            avail.sort(key=lambda m: 0 if any(k in m.lower() for k in ("llama", "mixtral", "gemma", "qwen")) else 1)
            for chosen in avail[:5]:
                try:
                    resp = client.chat.completions.create(
                        model=chosen,
                        messages=[{"role": "user", "content": prompt[:3500]}],
                        max_tokens=1400,
                        temperature=0.2,
                    )
                    if resp.choices[0].message.content:
                        return resp.choices[0].message.content
                except Exception:
                    continue
        except Exception as exc:
            print(f"[Warning] Groq LLM call failed ({exc}); using structured fallback.")

    if not api_key:
        top_picks = consensus_output.get("top_pick_per_branch", {})
        branch_lines = "\n".join(f"  • {b}: {p}" for b, p in top_picks.items())
        missing = missing_info_output.get("suggested_workup_flags", [])
        missing_str = "\n".join(f"  • {m}" for m in missing) if missing else "  • None — all critical fields present."
        primary_spec = next(iter(top_picks.values()), "Internal Medicine")

        spec_guidance = {
            "Cardiology": (
                "  • Differential Considerations (Rule-Out List): Acute coronary syndrome (ACS / NSTEMI), stable or unstable angina, hypertensive heart disease, demand ischemia, or cardiac arrhythmia.\n"
                "  • Affected Organ & Sub-Part Focus: Heart — Left coronary artery, Left ventricle myocardium, Aortic root.\n"
                "  • Recommended Diagnostic Workup: Serial 12-lead ECGs, high-sensitivity troponin I/T (0h/3h), lipid panel, echocardiogram, and stress testing if stable.\n"
                "  • Patient Precautions: Avoid strenuous physical exertion until cardiac evaluation is complete; monitor blood pressure & heart rate; seek immediate emergency care if chest pain radiates or worsens.\n"
                "  • Therapeutic Classes (For Clinician Review): Antiplatelets (e.g., aspirin), high-intensity statins, beta-blockers, ACE inhibitors/ARBs, and sublingual nitrates as clinically indicated."
            ),
            "Pulmonology": (
                "  • Differential Considerations: COPD exacerbation, community-acquired pneumonia, reactive airway disease, pulmonary embolism.\n"
                "  • Affected Organ Focus: Lungs — Bronchial tree, Pulmonary lobes, Pleura.\n"
                "  • Suggested Precautions: Monitor SpO2, avoid respiratory irritants/smoking, follow up with spirometry or chest imaging.\n"
                "  • Therapeutic Classes (For Clinician Review): Bronchodilators (SABA/LABA), inhaled corticosteroids, targeted antibiotics if infectious etiology confirmed."
            ),
            "Endocrinology": (
                "  • Differential Considerations: Poorly controlled Type 2 Diabetes Mellitus, metabolic syndrome, diabetic ketoacidosis risk.\n"
                "  • Affected Organ Focus: Pancreas — Islets of Langerhans, Endocrine vasculature.\n"
                "  • Suggested Precautions: Regular blood glucose monitoring, hydration, dietary glycemic control, foot/renal screening.\n"
                "  • Therapeutic Classes (For Clinician Review): Biguanides (metformin), SGLT2 inhibitors, GLP-1 receptor agonists, or insulin titration."
            ),
        }.get(
            primary_spec,
            (
                "  • Differential Considerations: Multi-systemic or specialty-specific etiology requiring targeted workup.\n"
                "  • Suggested Precautions: Correlate with physical exam, complete missing labs, and monitor vital signs.\n"
                "  • Therapeutic Classes (For Clinician Review): Guideline-directed symptomatic and disease-modifying therapy per specialist."
            ),
        )

        return (
            "[EXPLANATION ONLY — Specialty-Aware Clinical Decision-Support Brief]\n"
            f"• Consensus Status: {consensus_output.get('consensus_status')} "
            f"(Mean JSD: {consensus_output.get('mean_js_divergence', 'N/A')})\n"
            f"• Branch-by-Branch Specialty Signals:\n{branch_lines}\n"
            f"• Collaboration Recommendation: {consensus_output.get('collaboration_recommendation')}\n"
            f"• Missing Workup / Info Flags:\n{missing_str}\n"
            f"• Evidence Grounding: {len(similar_cases)} similar historical cases (FAISS) "
            f"& {len(pubmed_articles)} PubMed abstracts retrieved.\n"
            f"• Clinical & Therapeutic Considerations ({primary_spec} Focus — For Clinician Review Only):\n{spec_guidance}"
        )

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    return resp.choices[0].message.content or ""

