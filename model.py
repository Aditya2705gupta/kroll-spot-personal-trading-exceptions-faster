"""Anomaly flag on trade timing: IsolationForest fit on Q2 trades, scored on the Q3 test quarter (time split).

It looks for trades no rule catches: a large first trade in a name, at an odd hour, close to a fund trade or a
few days before the name joins the restricted list. Baseline: flag the largest trades against the employee's
own usual size. Writes data/anomaly_scores.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

DATA = Path(__file__).parent / "data"
TRAIN = ("2026-04-01", "2026-06-30")
TEST = ("2026-07-01", "2026-09-30")
FEATURES = ["off_hours", "log_size_ratio", "first_in_name", "days_to_fund", "days_before_restricted"]
CAP = 30


def features(trades: pd.DataFrame, fund: pd.DataFrame, restricted: pd.DataFrame) -> pd.DataFrame:
    t = trades.copy()
    t["trade_date"] = pd.to_datetime(t.trade_date)
    hm = t.trade_time.str.split(":", expand=True).astype(int)
    hour = hm[0] + hm[1] / 60
    t["off_hours"] = np.maximum(0, np.maximum(9.5 - hour, hour - 16)).round(2)
    t["size_ratio"] = (t.notional / t.groupby("employee_id").notional.transform("median")).round(2)
    t["log_size_ratio"] = np.log(t.size_ratio)
    t = t.sort_values(["trade_date", "trade_time", "trade_id"])
    t["first_in_name"] = (~t.duplicated(["employee_id", "ticker"])).astype(int)

    f = fund.assign(fd=pd.to_datetime(fund.trade_date))[["ticker", "fd"]]
    gap = t[["trade_id", "ticker", "trade_date"]].merge(f, on="ticker")
    gap["d"] = (gap.trade_date - gap.fd).dt.days.abs()
    t["days_to_fund"] = t.trade_id.map(gap.groupby("trade_id").d.min()).fillna(CAP).clip(upper=CAP).astype(int)

    r = restricted.assign(ad=pd.to_datetime(restricted.added_date))[["ticker", "ad"]]
    ahead = t[["trade_id", "ticker", "trade_date"]].merge(r, on="ticker")
    ahead["d"] = (ahead.ad - ahead.trade_date).dt.days
    ahead = ahead[ahead.d > 0]
    t["days_before_restricted"] = t.trade_id.map(ahead.groupby("trade_id").d.min()).fillna(CAP).clip(upper=CAP).astype(int)
    return t.sort_values("trade_id").reset_index(drop=True)


def fit_score(feat: pd.DataFrame) -> pd.DataFrame:
    train = feat[feat.trade_date.between(*TRAIN)]
    test = feat[feat.trade_date.between(*TEST)].copy()
    model = IsolationForest(n_estimators=300, random_state=42).fit(train[FEATURES])
    test["score"] = (-model.score_samples(test[FEATURES])).round(4)
    test["pct"] = test.score.rank(pct=True, method="first").round(4)
    test["size_pct"] = test.log_size_ratio.rank(pct=True, method="first").round(4)  # the baseline
    return test


def score(folder: Path = DATA) -> pd.DataFrame:
    read = lambda n: pd.read_csv(folder / f"{n}.csv")
    test = fit_score(features(read("trades"), read("fund_trades"), read("restricted_list")))
    cols = ["trade_id", "score", "pct", "size_pct", "off_hours", "size_ratio", "first_in_name", "days_to_fund", "days_before_restricted"]
    test[cols].to_csv(folder / "anomaly_scores.csv", index=False)
    return test[cols]
