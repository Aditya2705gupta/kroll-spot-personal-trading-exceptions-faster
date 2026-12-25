"""The rules engine on three small scenarios that differ from the main data, the hours model, the anomaly model
against its baseline, and the SQL engine against the Python one on Neon."""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from analysis import hours, model_vs_baseline  # noqa: E402
from rules import flags  # noqa: E402

D = pd.Timestamp


def world(trades, restricted=(), preclear=(), fund=()):
    t = pd.DataFrame(trades, columns=["trade_id", "employee_id", "ticker", "side", "trade_date"])
    t["trade_date"] = pd.to_datetime(t.trade_date)
    return {
        "trades": t,
        "employees": pd.DataFrame([("A1", "Investment", True), ("O1", "Operations", False)], columns=["employee_id", "dept", "access_person"]),
        "securities": pd.DataFrame([("EQ1", "equity"), ("EQ2", "equity"), ("ETF1", "etf")], columns=["ticker", "security_type"]),
        "restricted_list": pd.DataFrame([(a, D(b), D(c) if c else pd.NaT) for a, b, c in restricted], columns=["ticker", "added_date", "removed_date"]),
        "preclearances": pd.DataFrame([(e, k, s, D(r), D(v), True) for e, k, s, r, v in preclear],
                                      columns=["employee_id", "ticker", "side", "request_date", "valid_until", "approved"]),
        "fund_trades": pd.DataFrame([(k, s, D(d)) for k, s, d in fund], columns=["ticker", "side", "trade_date"]).assign(
            trade_date=lambda x: pd.to_datetime(x.trade_date)),
    }


def rules_for(w):
    f = flags(w, "2026-07-01", "2026-09-30")
    return {tid: sorted(f[f.trade_id == tid].rule) for tid in w["trades"].trade_id}


def test_restricted_name_removed_mid_quarter():
    w = world([("T1", "O1", "EQ1", "buy", "2026-07-10"), ("T2", "O1", "EQ1", "buy", "2026-08-20")],
              restricted=[("EQ1", "2026-06-01", "2026-08-01")])
    assert rules_for(w) == {"T1": ["restricted"], "T2": []}


def test_preclearance_applies_to_access_persons_and_non_exempt_products():
    w = world([("T1", "A1", "ETF1", "buy", "2026-07-10"),   # ETF: exempt
               ("T2", "O1", "EQ1", "buy", "2026-07-10"),    # not an access person
               ("T3", "A1", "EQ1", "buy", "2026-07-10"),    # access person, no pre-clearance
               ("T4", "A1", "EQ2", "buy", "2026-07-10"),    # pre-clearance expired the day before
               ("T5", "A1", "EQ2", "sell", "2026-07-10")],  # covered
              preclear=[("A1", "EQ2", "buy", "2026-07-08", "2026-07-09"), ("A1", "EQ2", "sell", "2026-07-09", "2026-07-10")])
    assert rules_for(w) == {"T1": [], "T2": [], "T3": ["no_preclearance"], "T4": ["no_preclearance"], "T5": []}


def test_blackout_edge_and_empty_quarter():
    w = world([("T1", "O1", "EQ1", "buy", "2026-07-03"), ("T2", "O1", "EQ1", "buy", "2026-07-02")],
              fund=[("EQ1", "buy", "2026-07-10")])
    assert rules_for(w) == {"T1": ["blackout"], "T2": []}
    empty = world([("T9", "O1", "EQ1", "buy", "2026-01-05")])
    assert flags(empty, "2026-07-01", "2026-09-30").empty


A = {"manual_setup_h": 3, "manual_min_per_trade": 4, "manual_min_per_note": 20, "engine_setup_h": 1,
     "engine_min_per_flag": 5, "engine_min_per_note": 5, "report_h": 3}


def test_hours_model():
    assert hours(A, 60, 3, 12, 6) == (11.0, 5.5)   # 3+4+1+3 and 1+1+0.5+3
    assert hours(A, 0, 0, 0, 0) == (6.0, 4.0)       # an empty quarter still costs setup and the report


def test_anomaly_model_beats_size_baseline():
    m = model_vs_baseline(0.02)
    assert m["model"] > m["baseline"]


@pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (ROOT / ".env").exists(), reason="needs DATABASE_URL (Neon)")
def test_sql_engine_matches_python_engine():
    from generate_dataset import generate
    from helpers import load, run
    from rules import load as load_csv
    generate()
    load()
    q = run("flag_queue")
    sql = {(t, r) for t, rs in zip(q.trade_id, q.rules) for r in rs.split(",") if r}
    py = flags(load_csv(ROOT / "data"), "2026-07-01", "2026-09-30")
    assert sql == set(zip(py.trade_id, py.rule))
    assert q.draft.str.contains(r"^E\d{3} (?:bought|sold) [\d,]+ \w+ on \d", regex=True).all()
