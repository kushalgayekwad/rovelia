import html
from typing import Any

import requests
from bs4 import BeautifulSoup
from jobspy import scrape_jobs

from db import init_db, upsert_jobs

CONFIG = {
    "search_term": "Technical Support Engineer",
    "location": "Bengaluru, India",
    "country_indeed": "India",
    "results_wanted": 15,
    "hours_old": 72,
    # Keep volumes modest to reduce 429 rate limits on LinkedIn
    "sites": ["indeed", "linkedin", "google"],
    # Public ATS board tokens (replace with companies you want to track)
    "greenhouse_boards": ["stripe", "cloudflare", "gitlab"],
    "lever_boards": ["plaid", "palantir"],
    # Optional keyword filter applied to Greenhouse/Lever roles
    "ats_keywords": ["support", "solutions", "engineer", "technical", "cloud", "tac"],
}


def strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(html.unescape(raw), "html.parser").get_text("\n")
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def matches_keywords(title: str, keywords: list[str]) -> bool:
    if not keywords:
        return True
    lower = title.lower()
    return any(kw.lower() in lower for kw in keywords)


def fetch_greenhouse(board_token: str) -> list[dict[str, Any]]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    results = []
    for item in resp.json().get("jobs", []):
        title = item.get("title", "")
        if not matches_keywords(title, CONFIG["ats_keywords"]):
            continue
        results.append(
            {
                "source": "greenhouse",
                "company": board_token.title(),
                "title": title,
                "location": (item.get("location") or {}).get("name", ""),
                "url": item.get("absolute_url", ""),
                "description": strip_html(item.get("content")),
                "date_posted": (item.get("updated_at") or "")[:10],
            }
        )
    return results


def fetch_lever(company: str) -> list[dict[str, Any]]:
    url = f"https://api.lever.co/v0/postings/{company}?mode=json"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    results = []
    for item in resp.json():
        title = item.get("text", "")
        if not matches_keywords(title, CONFIG["ats_keywords"]):
            continue
        cats = item.get("categories") or {}
        results.append(
            {
                "source": "lever",
                "company": company.title(),
                "title": title,
                "location": cats.get("location", ""),
                "url": item.get("hostedUrl", ""),
                "description": strip_html(item.get("descriptionPlain") or item.get("description")),
                "date_posted": "",
            }
        )
    return results


def fetch_jobspy() -> list[dict[str, Any]]:
    df = scrape_jobs(
        site_name=CONFIG["sites"],
        search_term=CONFIG["search_term"],
        location=CONFIG["location"],
        results_wanted=CONFIG["results_wanted"],
        hours_old=CONFIG["hours_old"],
        country_indeed=CONFIG["country_indeed"],
    )
    results = []
    for _, row in df.iterrows():
        results.append(
            {
                "source": str(row.get("site", "jobspy")),
                "company": str(row.get("company", "Unknown")),
                "title": str(row.get("title", "Untitled")),
                "location": str(row.get("location", "")),
                "url": str(row.get("job_url", "")),
                "description": str(row.get("description", "") or ""),
                "date_posted": str(row.get("date_posted", "") or ""),
            }
        )
    return results


def run_ingestion() -> dict[str, int]:
    init_db()
    collected: list[dict[str, Any]] = []
    errors = 0

    for board in CONFIG["greenhouse_boards"]:
        try:
            collected.extend(fetch_greenhouse(board))
        except Exception as exc:
            print(f"[greenhouse:{board}] error: {exc}")
            errors += 1

    for board in CONFIG["lever_boards"]:
        try:
            collected.extend(fetch_lever(board))
        except Exception as exc:
            print(f"[lever:{board}] error: {exc}")
            errors += 1

    try:
        collected.extend(fetch_jobspy())
    except Exception as exc:
        print(f"[jobspy] error: {exc}")
        errors += 1

    inserted = upsert_jobs(collected)
    return {"fetched": len(collected), "inserted": inserted, "errors": errors}


if __name__ == "__main__":
    summary = run_ingestion()
    print(f"Done: {summary}")
