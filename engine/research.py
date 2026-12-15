"""Research retrieval for Checkmate AI.

Search results are discovery leads. Original pages are fetched where possible.
No source is treated as proof merely because it appears in search results.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup
from ddgs import DDGS

USER_AGENT = (
    "Mozilla/5.0 (compatible; CheckmateAIResearch/1.0; "
    "+https://example.org/research-policy)"
)
TIMEOUT = 8
MAX_PAGE_CHARS = 9000

def clean_text(value: str, limit: int = 1000) -> str:
    value = re.sub(r"\s+", " ", value or "").strip()
    return value[:limit]

def domain_of(url: str) -> str:
    try:
        return (urlparse(url).netloc or "").lower().removeprefix("www.")
    except Exception:
        return ""

def source_category(domain: str) -> str:
    """A coarse source-type hint, not a credibility score."""
    d = domain.lower()
    if d.endswith((".gov", ".gov.in", ".nic.in")):
        return "Government / public institution"
    if d.endswith((".edu", ".ac.in")):
        return "Educational institution"
    if any(x in d for x in ("pubmed", "nature.com", "science.org",
                            "thelancet", "nejm", "arxiv", "doi.org")):
        return "Research / scholarly"
    if any(x in d for x in ("reuters", "apnews", "bbc", "theguardian",
                            "indianexpress", "thehindu", "factcheck")):
        return "News / fact-checking"
    return "Other web source"

def make_queries(claim: str) -> list[str]:
    candidates = [
        claim,
        f"{claim} evidence",
        f"{claim} study data official source",
        f"{claim} fact check",
    ]
    seen, output = set(), []
    for q in candidates:
        q = clean_text(q, 300)
        if q and q.casefold() not in seen:
            seen.add(q.casefold())
            output.append(q)
    return output

def _search_one(query: str, per_query: int) -> tuple[list[dict], list[str]]:
    found, errors = [], []
    try:
        results = DDGS().text(query, max_results=per_query)
        for item in results or []:
            url = item.get("href") or item.get("url") or ""
            if not url.startswith(("https://", "http://")):
                continue
            domain = domain_of(url)
            found.append({
                "title": clean_text(item.get("title"), 300) or "Untitled source",
                "search_snippet": clean_text(item.get("body"), 900),
                "url": url,
                "domain": domain,
                "source_type": source_category(domain),
                "page_status": "Not yet retrieved",
                "page_excerpt": "",
                "page_title": "",
            })
    except Exception as exc:
        errors.append(f"Search failed ({type(exc).__name__}).")
    return found, errors


def search_queries(queries: list[str], per_query: int = 5) -> tuple[list[dict], list[str]]:
    """Run independent searches concurrently; deduplicate results by URL."""
    if not queries:
        return [], []
    found, errors, seen = [], [], set()
    with ThreadPoolExecutor(max_workers=min(4, len(queries))) as pool:
        futures = [pool.submit(_search_one, query, per_query) for query in queries]
        for future in as_completed(futures):
            rows, issues = future.result()
            errors.extend(issues)
            for item in rows:
                url = item.get("url", "")
                if url and url not in seen:
                    seen.add(url)
                    found.append(item)
    return found[:12], errors

def fetch_page(source: dict) -> dict:
    result = dict(source)
    try:
        response = requests.get(
            source["url"], headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT, allow_redirects=True
        )
        result["final_url"] = response.url
        result["http_status"] = response.status_code
        content_type = response.headers.get("content-type", "").lower()
        if response.status_code >= 400:
            result["page_status"] = f"Page returned HTTP {response.status_code}"
            return result
        if "text/html" not in content_type:
            result["page_status"] = "Page is not HTML; original file should be opened"
            return result

        soup = BeautifulSoup(response.text[:1_500_000], "html.parser")
        for node in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
            node.decompose()
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        description = ""
        meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        if meta:
            description = meta.get("content", "")
        article = soup.find("article") or soup.find("main") or soup.body or soup
        text = clean_text(article.get_text(" ", strip=True), MAX_PAGE_CHARS)
        result["page_title"] = clean_text(title, 300)
        result["page_excerpt"] = text[:2200]
        result["page_description"] = clean_text(description, 700)
        result["page_status"] = "Original page retrieved" if len(text) > 250 else "Page retrieved; little readable text"
    except requests.RequestException as exc:
        result["page_status"] = f"Could not retrieve page ({type(exc).__name__})"
    except Exception as exc:
        result["page_status"] = f"Page parsing failed ({type(exc).__name__})"
    return result

def retrieve_sources(sources: list[dict], limit: int = 8) -> list[dict]:
    selected = sources[:limit]
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch_page, item): item for item in selected}
        for future in as_completed(futures):
            results.append(future.result())
    order = {item["url"]: i for i, item in enumerate(selected)}
    results.sort(key=lambda item: order.get(item["url"], 999))
    # Keep remaining search leads visible, clearly marked as not retrieved.
    return results + sources[limit:]
