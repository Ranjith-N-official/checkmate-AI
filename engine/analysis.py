

"""AI synthesis for Checkmate AI."""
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
        f"Retrieved {len(sources)} research sources, "
        f"including readable content from {len(retrieved)}."
        if sources else
        "No web sources were retrieved. This answer requires independent verification."
    )

    return {
        "verdict": "Unverified",
        "confidence": "Not assessed",
        "summary": summary,
        "key_findings": [],
        "evidence_gaps": [],
        "supporting": [],
        "contradicting": [],
        "source_breakdown": dict(categories),
        "retrieved_count": len(retrieved),
        "limitations": [
            "Retrieved sources are not automatically proof.",
            "Some websites may block automated access.",
            "The system does not issue a definitive truth verdict.",
        ],
        "analysis_mode": "AI-assisted research",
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
                "url": source.get("final_url")
                or source.get("url", ""),
                "excerpt": excerpt[:1200],
            })

    return evidence


def _build_prompt(claim: str, evidence: list[dict]) -> str:
    if evidence:
        evidence_text = json.dumps(evidence, ensure_ascii=False)
        evidence_instruction = """
Use the supplied sources as evidence.
Refer to sources using their IDs, such as [S1].
Do not claim a source proves something it does not say.
"""
    else:
        evidence_text = "No web sources were retrieved."
        evidence_instruction = """
Answer general knowledge questions using your knowledge.
For current events, live weather, future events and recent statistics,
never invent current information. Clearly state when verification is unavailable.
Do not invent sources or citations.
"""

    return f"""
You are Checkmate AI, an intelligent research and question-answering assistant.

USER QUESTION:
{claim}

AVAILABLE RESEARCH:
{evidence_text}

Provide a direct, useful answer.

Return a JSON object with these fields:
{{
  "short_answer": "A clear answer in 3 to 6 sentences.",
  "key_findings": ["Specific finding one", "Specific finding two"],
  "evidence_gaps": ["Important uncertainty or missing evidence"]
}}

Instructions:
- Use simple, understandable English.
- Answer the actual question first.
- Explain important context.
- Avoid generic filler.
- Do not invent facts, statistics, dates or citations.
- If sources are absent, distinguish general knowledge from verified research.
- If the question is simple, give a simple answer.
{evidence_instruction}
"""


def _parse_result(raw: str, model: str, provider: str) -> dict | None:
    raw = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.I | re.S)
    raw = re.sub(r"<\|.*?\|>", "", raw)
    raw = raw.replace("```json", "").replace("```", "").strip()

    if not raw:
        return None

    parsed = None

    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        # Recover a JSON object if the model added text around it.
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            try:
                parsed = json.loads(raw[start:end + 1])
            except (ValueError, TypeError):
                parsed = None

    # If the model returned a plain-text answer, do not discard it.
    if not isinstance(parsed, dict):
        return {
            "short_answer": raw[:2500],
            "key_findings": [],
            "evidence_gaps": [],
            "provider": provider,
            "model": model,
        }

    answer = str(parsed.get("short_answer") or "").strip()

    if not answer:
        return None

    findings = parsed.get("key_findings", [])
    gaps = parsed.get("evidence_gaps", [])

    if not isinstance(findings, list):
        findings = []
    if not isinstance(gaps, list):
        gaps = []

    return {
        "short_answer": answer[:2500],
        "key_findings": [
            str(x).strip()[:400]
            for x in findings[:5]
            if str(x).strip()
        ],
        "evidence_gaps": [
            str(x).strip()[:400]
            for x in gaps[:4]
            if str(x).strip()
        ],
        "provider": provider,
        "model": model,
    }


def optional_local_ai(claim: str, sources: list[dict]) -> dict:
    evidence = _prepare_evidence(sources)

    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    if not api_key:
        error = "GROQ_API_KEY is missing from the deployment environment."
        print("Checkmate AI:", error)
        return {
            "short_answer": "AI service configuration error: Groq API key is missing.",
            "key_findings": [],
            "evidence_gaps": ["The AI provider is not configured."],
            "provider": "Groq",
            "error": error,
        }

    try:
        client = OpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            timeout=60.0,
            max_retries=1,
        )

        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Checkmate AI. Answer the user's question "
                        "directly and return a valid JSON object."
                    ),
                },
                {
                    "role": "user",
                    "content": _build_prompt(claim, evidence),
                },
            ],
            max_completion_tokens=2048,
            temperature=0.2,
        )

        content = response.choices[0].message.content or ""

        result = _parse_result(content, model, "Groq")

        if result:
            if not evidence:
                result["evidence_gaps"].append(
                    "No web sources were retrieved; independently verify this answer."
                )
            return result

        raise ValueError(
            "Groq returned an empty or unreadable response."
        )

    except Exception as exc:
        error = f"{type(exc).__name__}: {str(exc)[:700]}"
        print("CHECKMATE GROQ FAILURE:", error)

        return {
            "short_answer": (
                "The AI provider request failed. "
                "The technical reason is recorded in the server logs."
            ),
            "key_findings": [],
            "evidence_gaps": [error],
            "provider": "Groq",
            "error": error,
        }
