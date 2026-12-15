
"""AI-powered investigation synthesis for Checkmate AI."""

from __future__ import annotations

import json
import os
import re
from collections import Counter

from openai import OpenAI


def build_analysis(claim: str, sources: list[dict]) -> dict:
    retrieved = [s for s in sources if s.get("page_excerpt")]
    categories = Counter(
        s.get("source_type", "Other web source") for s in sources
    )

    summary = (
        f"Retrieved readable content from {len(retrieved)} source(s). "
        "AI assessment is required before drawing conclusions."
        if sources else
        "No usable web sources were retrieved. The AI may still provide "
        "a general-knowledge answer, but current facts remain unverified."
    )

    return {
        "verdict": "Unverified",
        "confidence": "Not assessed",
        "summary": summary,
        "key_findings": [],
        "supporting": [],
        "contradicting": [],
        "evidence_gaps": [],
        "source_breakdown": dict(categories),
        "retrieved_count": len(retrieved),
        "limitations": [
            "Search results are research leads, not proof.",
            "Some sources may be incomplete or inaccessible.",
            "Current information requires up-to-date verification.",
            "No definitive truth verdict or calibrated confidence score is issued."
        ],
        "analysis_mode": "AI research synthesis"
    }


def _prepare_evidence(sources: list[dict]) -> list[dict]:
    evidence = []

    for i, source in enumerate(sources[:7], 1):
        excerpt = (
            source.get("page_excerpt")
            or source.get("search_snippet")
            or ""
        )

        if excerpt:
            evidence.append({
                "id": f"S{i}",
                "title": source.get("page_title")
                or source.get("title")
                or "Untitled source",
                "domain": source.get("domain", ""),
                "url": source.get("final_url")
                or source.get("url", ""),
                "excerpt": excerpt[:1100]
            })

    return evidence


def _build_prompt(claim: str, evidence: list[dict]) -> str:
    evidence_text = (
        json.dumps(evidence, ensure_ascii=False)
        if evidence else
        "No web sources were successfully retrieved."
    )

    return f"""
You are Checkmate AI, an intelligent research analyst.

USER QUESTION:
{claim}

AVAILABLE WEB EVIDENCE:
{evidence_text}

Your task is to produce a useful investigation report.

Return ONLY valid JSON with exactly these fields:

{{
  "short_answer": "A direct, useful answer in 3-5 sentences.",
  "key_findings": [
    "Specific finding",
    "Specific finding",
    "Specific finding"
  ],
  "evidence_gaps": [
    "A specific missing piece of evidence",
    "A specific uncertainty that remains"
  ],
  "claim_parts": [
    {{
      "text": "One distinct factual statement or testable part",
      "explanation": "What this part means and what should be checked"
    }}
  ]
}}

IMPORTANT RULES:

1. Actually answer the user's question. Do not give generic filler.
2. Break complicated or compound claims into separate, meaningful,
   independently testable statements.
3. Do not split a simple question into meaningless fragments.
4. For each claim part, explain what needs to be checked.
5. Evidence gaps must identify specific missing information, not generic
   statements such as "more research is needed".
6. If no web evidence exists, clearly distinguish general knowledge
   from verified current information.
7. For weather, current events, live scores, recent statistics and
   future events, never pretend to have live data.
8. Cite supplied evidence using IDs such as [S1] when relevant.
9. Never invent sources, citations, statistics, dates or facts.
10. Use simple, understandable English.
11. Return at least one claim part for a meaningful factual question.
"""


def _clean_model_text(value: str) -> str:
    value = re.sub(
        r"<think>.*?</think>", "", value or "", flags=re.I | re.S
    )
    value = re.sub(r"<\|.*?\|>", "", value)
    value = re.sub(r"```(?:json)?", "", value, flags=re.I)
    return value.replace("```", "").strip()


def _extract_json(raw: str) -> dict | None:
    raw = _clean_model_text(raw)

    if not raw:
        return None

    try:
        result = json.loads(raw)
        return result if isinstance(result, dict) else None
    except (ValueError, TypeError):
        pass

    start = raw.find("{")
    end = raw.rfind("}")

    if start < 0 or end <= start:
        return None

    try:
        result = json.loads(raw[start:end + 1])
        return result if isinstance(result, dict) else None
    except (ValueError, TypeError):
        return None


def _parse_result(raw: str, model: str, provider: str) -> dict | None:
    parsed = _extract_json(raw)

    if not parsed:
        return None

    answer = re.sub(
        r"\s+", " ", str(parsed.get("short_answer", ""))
    ).strip()

    if not answer:
        return None

    findings = parsed.get("key_findings", [])
    gaps = parsed.get("evidence_gaps", [])
    parts = parsed.get("claim_parts", [])

    if not isinstance(findings, list):
        findings = []

    if not isinstance(gaps, list):
        gaps = []

    if not isinstance(parts, list):
        parts = []

    clean_parts = []

    for item in parts[:6]:
        if isinstance(item, dict):
            part_text = str(item.get("text", "")).strip()
            explanation = str(item.get("explanation", "")).strip()
        else:
            part_text = str(item).strip()
            explanation = ""

        if part_text:
            clean_parts.append({
                "id": f"AI{len(clean_parts) + 1}",
                "text": part_text[:350],
                "explanation": explanation[:350]
            })

    return {
        "short_answer": answer[:1200],
        "key_findings": [
            str(x).strip()[:350]
            for x in findings[:5] if str(x).strip()
        ],
        "evidence_gaps": [
            str(x).strip()[:350]
            for x in gaps[:5] if str(x).strip()
        ],
        "claim_parts": clean_parts,
        "model": model,
        "provider": provider
    }


def optional_local_ai(claim: str, sources: list[dict]) -> dict | None:
    provider = os.getenv("CHECKMATE_AI_PROVIDER", "groq").lower()

    if provider != "groq":
        print(f"Checkmate AI: unsupported provider: {provider}")
        return None

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        print("Checkmate AI: GROQ_API_KEY is missing.")
        return None

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    evidence = _prepare_evidence(sources)

    try:
        client = OpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            timeout=90.0,
            max_retries=1
        )

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Checkmate AI. Follow the requested JSON "
                        "schema exactly. Give useful, specific answers."
                    )
                },
                {
                    "role": "user",
                    "content": _build_prompt(claim, evidence)
                }
            ],
            max_completion_tokens=1800,
            temperature=0.2,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content or ""
        result = _parse_result(content, model, "Groq")

        if not result:
            print("Checkmate AI: Groq returned invalid or incomplete JSON.")
            return None

        return result

    except Exception as exc:
        print(
            f"Checkmate AI Groq error: {type(exc).__name__}: {exc}"
        )
        return None
