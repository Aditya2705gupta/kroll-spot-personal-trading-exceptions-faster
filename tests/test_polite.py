"""The scraper only fetches pages a site's robots.txt allows."""
import functools
import http.server
import threading
from pathlib import Path

import pytest

from scraper import polite


@pytest.fixture()
def site(tmp_path: Path):
    (tmp_path / "public").write_text("ok")
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "x").write_text("secret")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_disallowed_by_robots(site):
    root, base = site
    (root / "robots.txt").write_text("User-agent: *\nDisallow: /private\n")
    assert polite.allowed(f"{base}/private/x") is False
    assert polite.allowed(f"{base}/public") is True


def test_get_refuses_disallowed(site):
    root, base = site
    (root / "robots.txt").write_text("User-agent: *\nDisallow: /private\n")
    with pytest.raises(PermissionError):
        polite.get(f"{base}/private/x")
    assert polite.get(f"{base}/public").text == "ok"


def test_missing_robots_404_is_allowed(site):
    _, base = site
    assert polite.allowed(f"{base}/public") is True
