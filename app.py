from flask import Flask, render_template, request, jsonify
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
import sqlite3
import json
import os
import re

from engine.research import make_queries, search_queries, retrieve_sources
from engine.analysis import AIError, ask_ai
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
    search_results, errors = search_queries(make_queries(claim)[:3], per_query=4)
    sources = retrieve_sources(search_results, limit=6)
    sources = map_source_relevance(extract_testable_claims(claim), sources)

    try:
        ai = ask_ai(claim, sources)
        status = "Completed"
    except AIError as exc:
        print(f"Checkmate AI: {exc}")
        ai = {
            "answer": f"No AI answer. {exc}",
            "verdict": "Unverified",
            "confidence": "Not assessed",
            "key_findings": [],
            "evidence_gaps": [],
            "claim_parts": [],
        }
        status = "AI failed"

    return {
        "claim": claim,
        "status": status,
        "summary": ai["answer"],
        "verdict": ai["verdict"],
        "confidence": ai["confidence"],
        "key_findings": ai["key_findings"],
        "evidence_gaps": ai["evidence_gaps"],
        "claim_parts": ai["claim_parts"],
        "sources": sources,
        "limitations": [
            "The verdict and confidence are AI estimates, not proof.",
            "Check the original sources before relying on the answer.",
        ],
        "search_errors": list(dict.fromkeys(errors)),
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
