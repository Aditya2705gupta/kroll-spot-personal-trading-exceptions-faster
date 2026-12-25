"""Fetch public pages politely: obey robots.txt, identify ourselves, and wait between requests."""
import time
import urllib.robotparser
from urllib.parse import urlsplit

import requests

USER_AGENT = "Mozilla/5.0 (portfolio project; contact via GitHub)"
DELAY_SECONDS = 1.0
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}
_last = 0.0


def allowed(url: str) -> bool:
    """True when the site's robots.txt lets us fetch url. No robots.txt (404) means allowed."""
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    if root not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        r = requests.get(f"{root}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=20)
        if r.status_code in (401, 403):
            rp.disallow_all = True  # the site won't even show its rules: treat as "no"
        elif r.status_code >= 400:
            rp.allow_all = True
        else:
            rp.parse(r.text.splitlines())
        _robots[root] = rp
    return _robots[root].can_fetch(USER_AGENT, url)


def get(url: str) -> requests.Response:
    """GET url if robots.txt allows it, at most one request per DELAY_SECONDS. Raises on 4xx/5xx."""
    global _last
    if not allowed(url):
        raise PermissionError(f"robots.txt does not allow {url}")
    time.sleep(max(0.0, _last + DELAY_SECONDS - time.monotonic()))
    _last = time.monotonic()
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    return r
