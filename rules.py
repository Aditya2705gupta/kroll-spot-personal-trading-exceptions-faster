"""Personal-trading rules engine (pandas). The SQL query `flag_queue` applies the same three rules on Neon;
tests/test_rules.py checks both flag the same trades.

Rules (one row per trade and rule broken):
- restricted:       trade in a name while it is on the restricted list
- no_preclearance:  access person, equity or bond, no approved pre-clearance covering the trade date and side
- blackout:         trade within BLACKOUT_DAYS calendar days of a fund trade in the same name
"""
from pathlib import Path

import pandas as pd

BLACKOUT_DAYS = 7
TABLES = ["trades", "employees", "securities", "restricted_list", "preclearances", "fund_trades"]
DATES = ["trade_date", "added_date", "removed_date", "request_date", "valid_until"]


def load(folder: Path) -> dict[str, pd.DataFrame]:
    out = {}
    for name in TABLES:
        df = pd.read_csv(folder / f"{name}.csv")
        for c in DATES:
            if c in df:
                df[c] = pd.to_datetime(df[c])
        out[name] = df
    return out


def flags(t: dict[str, pd.DataFrame], start: str, end: str) -> pd.DataFrame:
    tr = t["trades"][t["trades"].trade_date.between(start, end)]

    r = tr.merge(t["restricted_list"], on="ticker")
    r = r[(r.added_date <= r.trade_date) & (r.removed_date.isna() | (r.trade_date <= r.removed_date))]

    need = (tr.merge(t["employees"], on="employee_id").merge(t["securities"], on="ticker")
            .query("access_person and security_type in ['equity', 'bond']"))
    pc = need.merge(t["preclearances"].query("approved"), on=["employee_id", "ticker", "side"])
    covered = pc[(pc.request_date <= pc.trade_date) & (pc.trade_date <= pc.valid_until)].trade_id
    p = need[~need.trade_id.isin(covered)]

    b = tr.merge(t["fund_trades"], on="ticker", suffixes=("", "_fund"))
    b = b[(b.trade_date - b.trade_date_fund).dt.days.abs() <= BLACKOUT_DAYS]

    out = pd.concat([r[["trade_id"]].assign(rule="restricted"), p[["trade_id"]].assign(rule="no_preclearance"),
                     b[["trade_id"]].assign(rule="blackout")]).drop_duplicates()
    return out.sort_values(["trade_id", "rule"]).reset_index(drop=True)
