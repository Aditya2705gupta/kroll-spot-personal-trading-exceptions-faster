"""Loads data/*.csv into this project's own schema on Neon Postgres and runs the named queries in
sql/queries.sql. A query starts with a line `-- name: <query_name>`.
DATABASE_URL comes from the environment or .env (a Neon connection string)."""
import os
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).parent
SCHEMA = re.sub(r"\W", "_", ROOT.name.lower())  # one schema per project, named after its folder


def _env() -> str:
    for line in (ROOT / ".env").read_text().splitlines() if (ROOT / ".env").exists() else []:
        key, _, value = line.partition("=")
        if key.strip() and not line.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. Put the Neon connection string in .env.")
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def engine():
    return create_engine(_env())


def load(eng=None, keep_tables: bool = False) -> list[str]:
    """Load data/*.csv and data/live/*.csv into this project's tables.

    keep_tables=True empties and refills existing tables instead of replacing them: the weekly refresh job's
    login may write rows but doesn't own the tables."""
    eng = eng or engine()
    tables = []
    with eng.begin() as con:
        if not keep_tables:
            con.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"'))
        existing = set(pd.read_sql(text("select table_name from information_schema.tables where table_schema = :s"),
                                   con, params={"s": SCHEMA})["table_name"])
        for path in sorted([*(ROOT / "data").glob("*.csv"), *(ROOT / "data" / "live").glob("*.csv")]):
            if keep_tables and path.stem in existing:
                con.execute(text(f'TRUNCATE "{SCHEMA}"."{path.stem}"'))
                mode = "append"
            else:
                mode = "replace"
            pd.read_csv(path).to_sql(path.stem, con, schema=SCHEMA, if_exists=mode, index=False)
            tables.append(path.stem)
    return tables


def snapshot(path: Path, eng=None) -> None:
    """Write what GET /api/data would return to path, so the prototype works without the API."""
    import json
    import sys
    sys.path.insert(0, str(ROOT))
    from api.data import payload
    con = (eng or engine()).raw_connection()
    try:
        with con.driver_connection.cursor() as cur:
            cur.execute(f'SET search_path TO "{SCHEMA}"')
        path.write_text(json.dumps(payload(con.driver_connection)))
    finally:
        con.close()


def queries() -> dict[str, str]:
    parts = re.split(r"^-- name:\s*(\S+)\s*$", (ROOT / "sql" / "queries.sql").read_text(), flags=re.M)
    return {name: body.strip() for name, body in zip(parts[1::2], parts[2::2])}


def run(name: str, eng=None) -> pd.DataFrame:
    # SET LOCAL lasts one transaction, which is what Neon's pooled connections keep.
    with (eng or engine()).begin() as con:
        con.execute(text(f'SET LOCAL search_path TO "{SCHEMA}"'))
        return pd.read_sql(text(queries()[name]), con)


if __name__ == "__main__":
    import sys
    eng = engine()
    if "--load-only" in sys.argv:  # weekly refresh: reload the data, skip the queries
        print("loaded:", ", ".join(load(eng, keep_tables=True)))
        raise SystemExit
    if "--snapshot" in sys.argv:
        snapshot(Path(sys.argv[sys.argv.index("--snapshot") + 1]), eng)
        raise SystemExit
    print("loaded:", ", ".join(load(eng)))
    for name in queries():
        print(f"{name}: {len(run(name, eng))} rows")
