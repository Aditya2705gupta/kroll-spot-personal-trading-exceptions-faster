"""GET /api/data: the live numbers behind the prototype, as JSON.

Vercel runs this as a Python function. It connects with DATABASE_URL_READONLY, a login that can only read
this project's schema (its search_path is set to it). It runs the named queries in VIEWS from queries.sql
(copied next to this file on deploy) and returns {"fetched_at": ..., "views": {name: [rows]}}.
"""
import json
import os
import re
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler
from pathlib import Path

VIEWS: list[str] = ["flag_queue", "test_summary", "assumptions"]  # names of queries in sql/queries.sql that the prototype shows


def _queries() -> dict[str, str]:
    here = Path(__file__).resolve().parent
    sql = here / "queries.sql" if (here / "queries.sql").exists() else here.parent / "sql" / "queries.sql"
    parts = re.split(r"^-- name:\s*(\S+)\s*$", sql.read_text(), flags=re.M)
    return {n: b.strip() for n, b in zip(parts[1::2], parts[2::2])}


def _plain(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return float(v) if isinstance(v, Decimal) else v


def payload(con) -> dict:
    """Run VIEWS on a DB-API connection whose search_path is the project schema."""
    q = _queries()
    out = {}
    with con.cursor() as cur:
        for name in VIEWS:
            cur.execute(q[name])
            cols = [c[0] for c in cur.description]
            out[name] = [{c: _plain(v) for c, v in zip(cols, row)} for row in cur.fetchall()]
        cur.execute("""select table_name from information_schema.columns
                       where column_name = 'fetched_at' and table_schema = current_schema() limit 1""")
        t = cur.fetchone()
        fetched = None
        if t:
            cur.execute(f'select max(fetched_at) from "{t[0]}"')
            fetched = _plain(cur.fetchone()[0])
    return {"fetched_at": fetched, "views": out}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        import psycopg
        try:
            with psycopg.connect(os.environ["DATABASE_URL_READONLY"]) as con:
                body, status = json.dumps(payload(con)), 200
        except Exception as e:  # never leak connection details
            body, status = json.dumps({"error": type(e).__name__}), 500
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("cache-control", "public, max-age=300")
        self.end_headers()
        self.wfile.write(body.encode())
