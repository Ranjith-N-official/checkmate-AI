
"""Evidence organization and optional Groq/Ollama AI synthesis."""
from __future__ import annotations

import json
import os
import re
from collections import Counter

import requests
from openai import OpenAI


def build_analysis(claim: str, sources: list[dict]) -> dict:
    retrieved = [s for s in sources if s.get("page_excerpt")]
    categories = Counter(s.get("source_type", "Other web source") for s in sources)

    if sources:
        summary = (
            f"Found {len(sources)} research lead(s) and retrieved readable page "
            f"content from {len(retrieved)} source(s). These are leads for review, "
            "not a verified finding."
        )
    else:
        summary = (
            "No usable search results were retrieved. "
            "This does not support or refute the claim."
        )

    limitations = [
        "Search results and excerpts are leads, not proof.",
        "Some pages may block automated access or provide incomplete text.",
        "Source categories are broad labels, not reliability scores.",
        "The assessment is limited to retrieved material and may miss relevant evidence.",
        "The application does not issue a definitive truth verdict or calibrated confidence score.",
    ]

    return {
        "verdict": "Unverified",
        "confidence": "Not assessed",
        "summary": summary,
        "key_findings": [],
        "supporting": [],
        "contradicting": [],
        "source_breakdown": dict(categories),
        "retrieved_count": len(retrieved),
        "limitations": limitations,
        "analysis_mode": "transparent research organization",
    }


def _clean_model_text(value: str) -> str:
    value = re.sub(r"<think>.*?</think>", "", value or "", flags=re.I | re.S)
    value = re.sub(r"<\|.*?\|>", "", value)
    value = re.sub(r"```(?:json)?", "", value, flags=re.I)
    return value.replace("```", "").strip()


def _prepare_evidence(sources: list[dict]) -> list[dict]:
    evidence = []

    for i, source in enumerate(sources[:7], 1):
        excerpt = source.get("page_excerpt") or source.get("search_snippet") or ""

        if excerpt:
            evidence.append({
                "id": f"S{i}",
                "title": source.get("page_title") or source.get("title") or "Untitled source",
                "domain": source.get("domain", ""),
                "url": source.get("final_url") or source.get("url", ""),
                "excerpt": excerpt[:1100],
            })

    return evidence



def _build_prompt(claim: str, evidence: list[dict]) -> str:
    if evidence:
        evidence_text = json.dumps(evidence, ensure_ascii=False)
        evidence_rule = """
        Base your research assessment only on the supplied evidence.
        Cite sources using their IDs, such as [S1].
        Never invent citations or claim that evidence proves more than it does.
        """
    else:
        evidence_text = "No web sources were successfully retrieved."
        evidence_rule = """
        Answer using your general knowledge when appropriate.
        For current events, live weather, recent statistics, and future events,
        do not invent information. Clearly state when current verification
        is unavailable.
        Do not invent sources or citations.
        """

    return f"""
You are Checkmate AI, an intelligent research and explanation assistant.

USER QUESTION OR CLAIM:
{claim}

RETRIEVED EVIDENCE:
{evidence_text}

Create a useful, meaningful investigation report.

Return ONLY valid JSON:
{{
  "short_answer": "A clear AI-written summary in 3-5 sentences.",
  "key_findings": [
    "Important finding one",
    "Important finding two",
    "Important finding three"
  ],
  "evidence_gaps": [
    "What evidence is missing",
    "What remains uncertain"
  ]
}}

Rules:
- Use simple, understandable English.
- Give a direct answer, not generic filler.
- Explain important context.
- Keep findings specific to the question.
- Do not repeat the same point.
- Never fabricate evidence, sources, dates or statistics.
- Distinguish verified information from assumptions.
{evidence_rule}
"""




def _parse_result(raw: str, model: str, provider: str) -> dict | None:
    raw = _clean_model_text(raw)

    if not raw:
        return None

    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return None

    answer = re.sub(
        r"\s+", " ", str(parsed.get("short_answer", ""))
    ).strip()

    if not answer:
        return None

    findings = parsed.get("key_findings", [])
    gaps = parsed.get("evidence_gaps", [])

    if not isinstance(findings, list):
        findings = []

    if not isinstance(gaps, list):
        gaps = []

    return {
        "short_answer": answer[:900],
        "key_findings": [
            str(x).strip()[:300]
            for x in findings[:3]
            if str(x).strip()
        ],
        "evidence_gaps": [
            str(x).strip()[:250]
            for x in gaps[:2]
            if str(x).strip()
        ],
        "model": model,
        "provider": provider,
    }


def _groq_synthesis(claim: str, evidence: list[dict]) -> dict | None:
    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        return None

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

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
                        "You are a careful research analyst. "
                        "Return valid JSON only."
                    ),
                },
                {
                    "role": "user",
                    "content": _build_prompt(claim, evidence),
                },
            ],
            max_completion_tokens=1200,
            temperature=0.1,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content or ""

        return _parse_result(content, model, "Groq")

    except Exception as exc:
        print(f"Checkmate AI Groq error: {type(exc).__name__}: {exc}")
        return None


def _ollama_synthesis(claim: str, evidence: list[dict]) -> dict | None:
    if os.getenv("CHECKMATE_OLLAMA_ENABLED", "false").lower() != "true":
        return None

    endpoint = os.getenv(
        "CHECKMATE_OLLAMA_URL",
        "http://localhost:11434/api/generate"
    )
    model = os.getenv("CHECKMATE_OLLAMA_MODEL", "qwen3:4b")

    try:
        response = requests.post(
            endpoint,
            json={
                "model": model,
                "prompt": _build_prompt(claim, evidence),
                "stream": False,
                "format": "json",
                "think": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 500,
                },
            },
            timeout=120,
        )
        response.raise_for_status()

        payload = response.json()
        return _parse_result(
            payload.get("response", ""),
            model,
            "Ollama",
        )

    except Exception as exc:
        print(f"Checkmate AI Ollama error: {type(exc).__name__}: {exc}")
        return None


def optional_local_ai(claim: str, sources: list[dict]) -> dict | None:
    evidence = _prepare_evidence(sources)
    provider = os.getenv("CHECKMATE_AI_PROVIDER", "groq").lower()

    prompt = _build_prompt(claim, evidence) if evidence else f"""
You are Checkmate AI, a helpful question-answering assistant.

Answer this user's question directly and clearly:
{claim}

Rules:
- Give a useful answer in simple English.
- If it asks about current events, weather, live scores, or today's facts,
  do not invent current information.
- If you cannot verify current information, clearly say so.
- For general knowledge, answer using your knowledge.
- Do not invent sources or citations.
- Return ONLY valid JSON:
{{
  "short_answer": "Your direct answer",
  "key_findings": [],
  "evidence_gaps": ["No web sources were retrieved; this answer is not independently verified."]
}}
"""

    if provider == "groq":
        try:
            client = OpenAI(
                api_key=os.getenv("GROQ_API_KEY"),
                base_url="https://api.groq.com/openai/v1",
                timeout=60.0,
                max_retries=1,
            )
            response = client.chat.completions.create(
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
                messages=[
                    {
                        "role": "system",
                        "content": "You are Checkmate AI. Answer directly. Return valid JSON only."
                    },
                    {"role": "user", "content": prompt},
                ],
                max_completion_tokens=1200,
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or ""
            return _parse_result(content, os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"), "Groq")
        except Exception as exc:
            print(f"Checkmate Groq error: {type(exc).__name__}: {exc}")
            return None

    if provider == "ollama" and evidence:
        return _ollama_synthesis(claim, evidence)

    return None
