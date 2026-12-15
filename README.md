# Checkmate AI — Research Engine Upgrade

This version upgrades the first Checkmate AI prototype while preserving its existing Flask pages, theme, history and SQLite schema.

## What this version does

1. Creates several search formulations for a submitted claim.
2. Searches the web using the `ddgs` package.
3. Deduplicates results.
4. Attempts to retrieve the original HTML page for up to eight results.
5. Extracts page title, description and readable text.
6. Labels a broad source category based on domain patterns.
7. Saves the complete research record in SQLite.
8. Displays original-page excerpts and retrieval status in the report.
9. Splits multi-part statements into smaller, wording-preserving testable parts.
10. Maps retrieved sources to claim parts using transparent keyword overlap indicators.

## Important accuracy boundary

This is a research and evidence-collection upgrade, **not a fully autonomous fact-verification system**. It does not automatically decide that a source supports or contradicts a claim. Claim decomposition is a heuristic split of the submitted wording; it can miss or mis-split complex statements. Source-to-claim percentages are lexical overlap indicators only, not semantic relevance, credibility, or proof. Domain categories are hints, not source credibility scores. Search snippets and extracted text can be incomplete or misleading. The verdict therefore remains `Unverified` and confidence remains `Not assessed`.

An optional local Ollama synthesis hook is included. It is disabled by default, requires a separately installed local Ollama server and model, and still does not make the verdict authoritative.

## Install / update

Back up your current project folder first. Extract this package and replace the project files with the files in this folder. Keep your existing `checkmate.db` if you want to retain your investigation history.

From the project folder, activate your virtual environment and run:

```bash
source venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

If your old Flask server is running, stop it with `Ctrl+C` before starting the updated version.

## Optional local model

1. Install Ollama separately and download a model supported by your Mac.
2. Copy `.env.example` to `.env`.
3. Set `CHECKMATE_OLLAMA_ENABLED=true`.
4. Set the model name to the model you downloaded.
5. Restart Flask.

Local model output is treated as a draft synthesis of the retrieved excerpts, not verified fact.

## Project layout

```text
Checkmate_AI/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── .env.example
├── engine/
│   ├── __init__.py
│   ├── research.py
│   └── analysis.py
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── history.html
│   └── error.html
└── static/
    ├── css/style.css
    └── js/app.js
```

## Before public deployment

Set a private secret key, turn off debug mode, add authentication and rate limits, review search provider terms, protect stored investigation data, and implement source-level verification with evaluation tests. Do not expose the local Ollama endpoint publicly.
