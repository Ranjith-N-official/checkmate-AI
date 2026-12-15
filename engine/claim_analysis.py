"""Claim decomposition and transparent source-to-claim relevance mapping.

Textual relevance is a navigation aid only. It is not evidence of truth or support.
"""
from __future__ import annotations
import re
from collections import Counter

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than", "that", "this",
    "these", "those", "to", "of", "in", "on", "at", "for", "from", "by", "with",
    "as", "is", "are", "was", "were", "be", "been", "being", "it", "its", "they",
    "their", "them", "he", "she", "his", "her", "we", "our", "you", "your", "who",
    "what", "when", "where", "why", "how", "has", "have", "had", "will", "would",
    "can", "could", "should", "may", "might", "do", "does", "did", "not", "no", "yes",
    "according", "claims", "claim", "says", "said", "reportedly", "allegedly"
}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2 and t not in STOPWORDS]


def extract_testable_claims(text: str, maximum: int = 6) -> list[dict]:
    """Split clear sentence/clause boundaries without inventing facts."""
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    if not normalized:
        return []
    parts = re.split(r"(?<=[.!?;])\s+", normalized)
    clauses: list[str] = []
    for part in parts:
        part = part.strip(" \t\r\n.;")
        if len(part) < 12:
            continue
        # Split only explicit conjunctions when both sides look substantive.
        split = re.split(r"\s+(?:and also|while|whereas|but also)\s+", part, flags=re.I)
        if len(split) == 1 and len(part) > 150:
            split = re.split(r"\s+and\s+(?=[A-Z0-9])", part)
        for clause in split:
            clause = clause.strip()
            if len(clause) >= 12:
                clauses.append(clause)
    if not clauses:
        clauses = [normalized]
    unique: list[str] = []
    seen = set()
    for clause in clauses:
        key = clause.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(clause)
    return [
        {"id": i + 1, "text": clause, "terms": _tokens(clause)}
        for i, clause in enumerate(unique[:maximum])
    ]


def map_source_relevance(claims: list[dict], sources: list[dict]) -> list[dict]:
    """Attach lexical overlap indicators; never call them support/contradiction."""
    mapped = []
    for source_index, source in enumerate(sources, 1):
        content = " ".join([
            source.get("page_title") or source.get("title") or "",
            source.get("page_description") or "",
            source.get("page_excerpt") or "",
            source.get("search_snippet") or "",
        ])
        source_terms = set(_tokens(content))
        matches = []
        for claim in claims:
            claim_terms = set(claim.get("terms") or _tokens(claim.get("text", "")))
            if not claim_terms:
                continue
            overlap = claim_terms & source_terms
            score = round((len(overlap) / len(claim_terms)) * 100)
            if score >= 12:
                matches.append({
                    "claim_id": claim["id"],
                    "claim_text": claim["text"],
                    "match_score": score,
                    "matched_terms": sorted(overlap)[:12],
                    "interpretation": "Textual match only — inspect the source to determine what it actually says."
                })
        mapped.append({
            **source,
            "source_number": source_index,
            "relevance_matches": sorted(matches, key=lambda item: item["match_score"], reverse=True),
        })
    return mapped
