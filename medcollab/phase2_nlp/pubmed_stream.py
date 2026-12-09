"""
Live PubMed Abstract Streamer via NCBI Entrez API (esearch + efetch).

Fetched per query on-demand — NEVER bulk-downloaded to disk.
"""

from typing import Dict, List
from Bio import Entrez


def fetch_pubmed_abstracts(
    query: str,
    email: str = "medcollab-prototype@example.org",
    max_results: int = 5,
) -> List[Dict[str, str]]:
    """
    [EXPLANATION / EVIDENCE RETRIEVAL ONLY]
    Stream PubMed abstracts live for a clinical query using NCBI Entrez.
    """
    Entrez.email = email
    search_handle = Entrez.esearch(db="pubmed", term=query, retmax=max_results, sort="relevance")
    search_results = Entrez.read(search_handle)
    search_handle.close()

    id_list = search_results.get("IdList", [])
    if not id_list:
        return []

    fetch_handle = Entrez.efetch(db="pubmed", id=",".join(id_list), rettype="abstract", retmode="xml")
    records = Entrez.read(fetch_handle)
    fetch_handle.close()

    articles: List[Dict[str, str]] = []
    for article in records.get("PubmedArticle", []):
        medline = article.get("MedlineCitation", {})
        pmid = str(medline.get("PMID", ""))
        art_data = medline.get("Article", {})
        title = str(art_data.get("ArticleTitle", ""))
        abstract_parts = art_data.get("Abstract", {}).get("AbstractText", [])
        abstract_text = " ".join(str(p) for p in abstract_parts)
        if title or abstract_text:
            articles.append({
                "pmid": pmid,
                "title": title,
                "abstract": abstract_text,
            })
    return articles

