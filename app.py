from flask import Flask, render_template, request, jsonify
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
import sqlite3
import json
import os
import re

from engine.research import make_queries, search_queries, retrieve_sources
from engine.analysis import build_analysis, optional_local_ai
from engine.claim_analysis import extract_testable_claims, map_source_relevance

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "checkmate.db"
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "local-development-key-change-before-deploy")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'completed',
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db.commit()

def clean_text(value, max_length=1000):
    return re.sub(r"\s+", " ", (value or "")).strip()[:max_length]





def build_investigation(claim):
    # Rule-based fallback is retained for search query generation.
    fallback_parts = extract_testable_claims(claim)

    query_pool = []
    for part in fallback_parts:
        query_pool.extend(make_queries(part["text"])[:2])

    queries = list(dict.fromkeys(query_pool))[:6] or make_queries(claim)

    search_results, errors = search_queries(queries, per_query=3)
    sources = retrieve_sources(search_results, limit=6)

    # Preserve existing source relevance mapping.
    sources = map_source_relevance(fallback_parts, sources)

    analysis = build_analysis(claim, sources)

    # Groq generates the answer, findings, evidence gaps and claim breakdown.
    ai_result = optional_local_ai(claim, sources)

    if ai_result:
        analysis["local_ai_assessment"] = ai_result
        analysis["analysis_mode"] = f'{ai_result.get("provider", "AI")} AI synthesis'
        analysis["summary"] = ai_result["short_answer"]
        analysis["key_findings"] = ai_result.get("key_findings", [])
        analysis["evidence_gaps"] = ai_result.get("evidence_gaps", [])

        # Prefer AI-generated claim breakdown; use fallback if unavailable.
        ai_parts = ai_result.get("claim_parts") or []
        claim_parts = ai_parts if ai_parts else fallback_parts

    else:
        analysis["summary"] = (
            "The AI service could not generate an assessment. "
            "Please try again later."
        )
        analysis["key_findings"] = []
        analysis["evidence_gaps"] = [
            "AI assessment failed. Check the server logs and Groq configuration."
        ]
        claim_parts = fallback_parts

    analysis["verdict"] = "Unverified"
    analysis["confidence"] = "Not assessed"

    status = "Research completed" if sources else "Research unavailable"

    return {
        "claim": claim,
        "claim_parts": [
            {
                "id": p.get("id", f"P{i + 1}"),
                "text": p.get("text", ""),
                "explanation": p.get("explanation", "")
            }
            for i, p in enumerate(claim_parts)
            if p.get("text")
        ],
        "status": status,
        "verdict": "Unverified",
        "confidence": "Not assessed",
        "summary": analysis["summary"],
        "supporting": analysis.get("supporting", []),
        "contradicting": analysis.get("contradicting", []),
        "key_findings": analysis.get("key_findings", []),
        "evidence_gaps": analysis.get("evidence_gaps", []),
        "sources": sources,
        "source_breakdown": analysis.get("source_breakdown", {}),
        "retrieved_count": analysis.get("retrieved_count", 0),
        "limitations": analysis.get("limitations", []),
        "search_errors": list(dict.fromkeys(errors)),
        "analysis": analysis
    }




@app.route("/")
def index():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, claim, status, created_at FROM investigations ORDER BY id DESC LIMIT 6"
        ).fetchall()
    return render_template("index.html", investigations=rows)

@app.route("/investigate", methods=["POST"])
def investigate():
    data = request.get_json(silent=True) or request.form
    claim = clean_text(data.get("claim"), 1000)
    if len(claim) < 8:
        return jsonify({"error": "Please enter a claim with at least 8 characters."}), 400

    result = build_investigation(claim)
    created_at = datetime.now(timezone.utc).isoformat()
    with get_db() as db:
        cursor = db.execute(
            "INSERT INTO investigations (claim, status, result_json, created_at) VALUES (?, ?, ?, ?)",
            (claim, result["status"], json.dumps(result), created_at)
        )
        db.commit()
        investigation_id = cursor.lastrowid

    result["id"] = investigation_id
    result["created_at"] = created_at
    return jsonify(result)

@app.route("/history")
def history():
    with get_db() as db:
        rows = db.execute(
            "SELECT id, claim, status, created_at FROM investigations ORDER BY id DESC"
        ).fetchall()
    return render_template("history.html", investigations=rows)

@app.route("/api/investigation/<int:investigation_id>")
def get_investigation(investigation_id):
    with get_db() as db:
        row = db.execute(
            "SELECT id, result_json, created_at FROM investigations WHERE id = ?",
            (investigation_id,)
        ).fetchone()
    if row is None:
        return jsonify({"error": "Investigation not found."}), 404
    result = json.loads(row["result_json"])
    result["id"] = row["id"]
    result["created_at"] = row["created_at"]
    return jsonify(result)

@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "The submitted content is too large. Please keep it under 2 MB."}), 413

@app.errorhandler(500)
def server_error(_error):
    return render_template("error.html"), 500

init_db()

if __name__ == "__main__":
    app.run(debug=False, port=5000)
