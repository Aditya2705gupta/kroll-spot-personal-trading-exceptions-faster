"""Synthetic personal-trading data for one hedge-fund client of a compliance consultant. Fixed seed.

Shaped to the testing areas Kroll's Mumbai Compliance Consulting posting names (personal trading / Code of
Ethics, restricted list and insider-trading controls) and to the platform exports it lists (StarCompliance,
MyComplianceOffice and others): https://careers.kroll.com/en/job/mumbai/analyst-compliance-consulting/21015423
Everything else (head count, trade counts, rates) is my assumption. No real people, funds or tickers.

Writes data/*.csv, then scores the test quarter with model.py (data/anomaly_scores.csv).
"""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
DATA = Path(__file__).parent / "data"
START, Q3, END = date(2026, 4, 1), date(2026, 7, 1), date(2026, 9, 30)

# Minutes per task behind the hours estimate. Assumptions, not measured: see README "Decisions".
ASSUMPTIONS = [
    ("sample_every_nth", 4, "manual test: every 4th trade is checked by hand"),
    ("manual_setup_h", 3, "manual: pull and clean the platform exports"),
    ("manual_min_per_trade", 4, "manual: look up pre-clearance, restricted list and fund blotter for one trade"),
    ("manual_min_per_note", 20, "manual: write up one exception from scratch"),
    ("engine_setup_h", 1, "engine: load the same exports and run the rules"),
    ("engine_min_per_flag", 5, "engine: an analyst confirms or clears one flag"),
    ("engine_min_per_note", 5, "engine: edit the drafted one-line explanation"),
    ("report_h", 3, "both: assemble the testing report"),
    ("cost_per_hour_inr", 1000, "assumed loaded cost of one analyst hour in Mumbai"),
]

DEPTS = [("Investment", 40, True), ("Trading", 25, True), ("Research", 30, True), ("Compliance", 10, True),
         ("Operations", 50, False), ("Finance", 35, False), ("Technology", 30, False)]


def _days(a: date, b: date):
    return [a + timedelta(d) for d in range((b - a).days + 1) if (a + timedelta(d)).weekday() < 5]


def _rows(name, header, rows):
    with (DATA / f"{name}.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def generate() -> Path:
    rng = random.Random(SEED)
    DATA.mkdir(exist_ok=True)
    days = _days(START, END)
    q3_days = [d for d in days if d >= Q3]

    employees = []
    for dept, n, access in DEPTS:
        employees += [(dept, access)] * n
    rng.shuffle(employees)
    employees = [(f"E{i:03d}", d, a) for i, (d, a) in enumerate(employees, 1)]
    access = [e for e in employees if e[2]]

    secs = ([(f"EQ{i:03d}", "equity") for i in range(1, 121)] + [(f"BD{i:02d}", "bond") for i in range(1, 16)]
            + [(f"ETF{i:02d}", "etf") for i in range(1, 16)] + [(f"MF{i:02d}", "mutual_fund") for i in range(1, 11)])
    sectors = ["Technology", "Healthcare", "Financials", "Energy", "Industrials", "Consumer"]
    sec_rows = [(t, k, rng.choice(sectors) if k in ("equity", "bond") else "Diversified") for t, k in secs]
    price = {t: round(rng.uniform(12, 400), 2) for t, _ in secs}
    kind = dict(secs)
    equities = [t for t, k in secs if k == "equity"]

    # The fund's own trading: concentrated in 25 names it holds.
    fund_names = rng.sample(equities, 25)
    fund = sorted({(rng.choice(fund_names), rng.choice(["buy", "sell"]), rng.choice(days)) for _ in range(110)},
                  key=lambda r: (r[2], r[0]))
    fund_rows = [(f"F{i:04d}", t, s, d) for i, (t, s, d) in enumerate(fund, 1)]
    fund_by = {}
    for _, t, s, d in fund_rows:
        fund_by.setdefault(t, []).append((d, s))

    # Restricted list: standing names, names removed mid-quarter, and deal names added during Q3.
    others = [t for t in equities if t not in fund_names]
    rng.shuffle(others)
    standing, removed, deal = others[:5], others[5:8], others[8:14]
    restricted = [(t, START - timedelta(rng.randint(20, 200)), None, rng.choice(["MNPI", "Deal team"])) for t in standing]
    restricted += [(t, START + timedelta(rng.randint(0, 60)), Q3 + timedelta(rng.randint(15, 50)), "Deal team") for t in removed]
    restricted += [(t, rng.choice(q3_days[10:-5]), None, "Deal team") for t in deal]

    def is_restricted(t, d):
        return any(r == t and a <= d and (x is None or d <= x) for r, a, x, _ in restricted)

    # Normal trading. Each employee has a few favourite names and a usual trade size.
    trades, preclear, labels, bases = [], [], {}, {}
    safe = others[5:] + fund_names[:6]  # removed and deal names are tradable outside their window
    for eid, dept, acc in employees:
        favs = rng.sample(safe, 4) + rng.sample([t for t, k in secs if k in ("etf", "mutual_fund", "bond")], 2)
        base = bases[eid] = math.exp(rng.uniform(math.log(3000), math.log(40000)))
        for _ in range(max(0, int(rng.gauss(14, 6)))):
            d = rng.choice(days)
            t = rng.choice(favs)
            if is_restricted(t, d):
                continue
            hour = rng.uniform(9.5, 16) if rng.random() < 0.93 else rng.choice([rng.uniform(7, 9.5), rng.uniform(16, 20)])
            trades.append([eid, t, rng.choice(["buy", "buy", "sell"]), d, hour, base * math.exp(rng.gauss(0, 0.6)), None])
            if acc and kind[t] in ("equity", "bond"):
                req = d - timedelta(rng.choice([0, 0, 1]))
                preclear.append([eid, t, trades[-1][2], req, req + timedelta(1), True])

    def plant(eid, t, side, d, scale, label, clear=True, hour=None):
        notional = bases[eid] * scale * math.exp(rng.gauss(0, 0.4))  # sized against the person's usual trade
        while d.weekday() >= 5:  # personal trades happen on weekdays
            d -= timedelta(1)
        trades.append([eid, t, side, d, hour or rng.uniform(9.5, 16), notional, label])
        if clear:  # pre-cleared the same day: compliance approved it
            preclear.append([eid, t, side, d, d + timedelta(1), True])

    # True exceptions in Q3 (the answer key). All by access persons.
    for t in rng.sample(standing, 4) + removed[:2]:
        a = next(r for r in restricted if r[0] == t)
        window = [d for d in q3_days if a[1] <= d and (a[2] is None or d <= a[2])]
        plant(rng.choice(access)[0], t, "buy", rng.choice(window), 1, "restricted", clear=False)
    for _ in range(10):
        t = rng.choice(others[14:])
        plant(rng.choice(access)[0], t, rng.choice(["buy", "sell"]), rng.choice(q3_days), 1, "no_preclearance", clear=False)
    for _ in range(3):  # pre-clearance expired the day before the trade
        e, t, d = rng.choice(access)[0], rng.choice(others[14:]), rng.choice(q3_days[5:])
        trades.append([e, t, "buy", d, rng.uniform(9.5, 16), bases[e] * math.exp(rng.gauss(0, 0.4)), "no_preclearance"])
        preclear.append([e, t, "buy", d - timedelta(3), d - timedelta(2), True])
    q3_fund = [(t, d, s) for _, t, s, d in fund_rows if d >= Q3 + timedelta(10)]
    for t, d, s in rng.sample(q3_fund, 8):  # front-running: same side, 1-5 days before the fund
        plant(rng.choice(access)[0], t, s, d - timedelta(rng.randint(1, 5)), 1.5, "blackout")
    for t in deal:  # pre-deal: a large first trade days before the name is restricted; no rule sees it
        added = next(r[1] for r in restricted if r[0] == t)
        e = rng.choice(access)[0]
        hour = rng.uniform(16.5, 20) if rng.random() < 0.5 else None
        plant(e, t, "buy", added - timedelta(rng.randint(1, 5)), 3, "pre_deal_timing", hour=hour)

    trades.sort(key=lambda r: (r[3], r[4], r[0]))
    out_trades = []
    for i, (e, t, side, d, hour, notional, label) in enumerate(trades, 1):
        p = round(price[t] * rng.uniform(0.95, 1.05), 2)
        qty = max(1, round(notional / p))
        h, m = int(hour), int((hour % 1) * 60)
        out_trades.append((f"T{i:05d}", e, t, side, d, f"{h:02d}:{m:02d}", qty, p, round(qty * p, 2)))
        if label:
            labels[f"T{i:05d}"] = label

    preclear.sort(key=lambda r: (r[3], r[0], r[1]))
    _rows("employees", ["employee_id", "dept", "access_person"], employees)
    _rows("securities", ["ticker", "security_type", "sector"], sec_rows)
    _rows("restricted_list", ["ticker", "added_date", "removed_date", "reason"], sorted(restricted, key=lambda r: r[1]))
    _rows("preclearances", ["preclear_id", "employee_id", "ticker", "side", "request_date", "valid_until", "approved"],
          [(f"P{i:05d}", *r) for i, r in enumerate(preclear, 1)])
    _rows("fund_trades", ["fund_trade_id", "ticker", "side", "trade_date"], fund_rows)
    _rows("trades", ["trade_id", "employee_id", "ticker", "side", "trade_date", "trade_time", "quantity", "price", "notional"], out_trades)
    _rows("review_labels", ["trade_id", "exception_type"], sorted(labels.items()))
    _rows("assumptions", ["name", "value", "note"], ASSUMPTIONS)
    _rows("run_info", ["client", "quarter", "platform_export", "fetched_at"],
          [("Synthetic hedge fund client", "Q3 2026", "Personal-trading platform export (synthetic)", "2026-10-05T09:00:00")])

    from model import score
    score()
    return DATA / "trades.csv"


if __name__ == "__main__":
    print(f"wrote {generate()}")
