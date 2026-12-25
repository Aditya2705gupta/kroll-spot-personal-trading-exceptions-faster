"""TEMPLATE: replace. Scrape public data with requests + BeautifulSoup into data/live/*.csv.

Rules: only sources from workflow/data/live_sources.md or RESEARCH.md links; polite.get checks robots.txt
and waits between requests; no login pages, no personal data. Every row gets the same fetched_at (UTC).
Run: .venv/bin/python scraper/scrape.py
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup

try:
    from scraper import polite
except ImportError:  # run as a script
    import polite

OUT = Path(__file__).resolve().parent.parent / "data" / "live"


def save(name: str, rows: list[dict]) -> Path:
    """Write rows to data/live/<name>.csv with a fetched_at column."""
    if not rows:
        raise SystemExit(f"{name}: no rows scraped; the page may have changed")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = OUT / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0].keys(), "fetched_at"])
        w.writeheader()
        w.writerows({**r, "fetched_at": stamp} for r in rows)
    return path


def main() -> None:
    # Example shape; replace with the real source.
    # soup = BeautifulSoup(polite.get("https://example.org/stats").text, "html.parser")
    # rows = [{"month": tr.th.text.strip(), "value": tr.td.text.strip()} for tr in soup.select("table tr") if tr.td]
    # save("stats", rows)
    raise SystemExit("scraper/scrape.py is still the template")


if __name__ == "__main__":
    main()
