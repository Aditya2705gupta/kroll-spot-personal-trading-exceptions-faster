"""The business case: analyst hours for one client's quarterly personal-trading test, manual sample vs the
engine, plus the anomaly model against its size-only baseline. Prints every number the README and report use
and draws report/chart.png. Needs the tables on Neon (run helpers.py first)."""
import math
from pathlib import Path

import pandas as pd

from helpers import run

ROOT = Path(__file__).parent
DEFAULT_TOP = 0.02  # anomaly flags: top 2% of the quarter's trades


def hours(a: dict, sample: int, manual_found: int, flags: int, confirmed: int) -> tuple[float, float]:
    """Manual hours and engine hours for one quarterly test. `a` is the assumptions table as {name: value}."""
    manual = a["manual_setup_h"] + sample * a["manual_min_per_trade"] / 60 + manual_found * a["manual_min_per_note"] / 60 + a["report_h"]
    engine = a["engine_setup_h"] + flags * a["engine_min_per_flag"] / 60 + confirmed * a["engine_min_per_note"] / 60 + a["report_h"]
    half_up = lambda x: math.floor(x * 10 + 0.5) / 10  # same rounding as Math.round on the page
    return half_up(manual), half_up(engine)


def engine_flags(queue: pd.DataFrame, top: float) -> pd.DataFrame:
    """Flags the analyst reviews: every rule flag, plus anomalies in the top `top` share of trades."""
    return queue[(queue.rules != "") | (queue.anomaly_pct >= round(1 - top, 4))]


def model_vs_baseline(top: float) -> dict:
    s = pd.read_csv(ROOT / "data" / "anomaly_scores.csv")
    lab = pd.read_csv(ROOT / "data" / "review_labels.csv")
    pre = set(lab[lab.exception_type == "pre_deal_timing"].trade_id)
    cut = round(1 - top, 4)
    return {"k": int((s.pct >= cut).sum()), "pre_deal": len(pre),
            "model": len(pre & set(s[s.pct >= cut].trade_id)),
            "baseline": len(pre & set(s[s.size_pct >= cut].trade_id))}


def main():
    a = dict(zip(*run("assumptions")[["name", "value"]].T.values))
    t = run("test_summary").iloc[0]
    q = run("flag_queue")
    f = engine_flags(q, DEFAULT_TOP)
    rule_only = q[q.rules != ""]
    manual_h, engine_h = hours(a, t.manual_sample, t.manual_caught, len(f), int(f.true_exception.sum()))
    print(f"Q3 trades {t.trades}, traders {t.traders}, true exceptions {t.true_exceptions} ({t.rule_breaches} rule breaches)")
    print(f"manual: every {a['sample_every_nth']}th trade = {t.manual_sample} checked, caught {t.manual_caught} of {t.true_exceptions}, {manual_h} h")
    print(f"rules only: {len(rule_only)} flags, {int(rule_only.true_exception.sum())} true")
    print(f"engine (rules + top {DEFAULT_TOP:.0%}): {len(f)} flags, caught {int(f.true_exception.sum())} of {t.true_exceptions}, "
          f"precision {f.true_exception.mean():.1%}, {engine_h} h")
    saved = manual_h - engine_h
    print(f"saved {saved:.1f} h per client quarter = Rs {saved * a['cost_per_hour_inr']:,.0f} at Rs {a['cost_per_hour_inr']}/h assumed; "
          f"{saved * 4:.1f} h a year per client")
    for top in (0.01, 0.02, 0.03, 0.05):
        m = model_vs_baseline(top)
        print(f"top {top:.0%} ({m['k']} flags): model finds {m['model']} of {m['pre_deal']} pre-deal trades, size baseline {m['baseline']}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(8, 3), dpi=150)
    for axis, vals, title in [(ax[0], [manual_h, engine_h], "Analyst hours per quarterly test"),
                              (ax[1], [t.manual_caught, int(f.true_exception.sum())], f"True exceptions caught (of {t.true_exceptions})")]:
        bars = axis.barh(["Manual sample", "Engine"], vals, color=["#a4b0bc", "#14487f"])
        axis.bar_label(bars, padding=3)
        axis.set_title(title, fontsize=10, loc="left")
        axis.spines[["top", "right"]].set_visible(False)
        axis.invert_yaxis()
    fig.suptitle("One synthetic client, Q3 2026", fontsize=8, x=0.01, ha="left", color="#445564")
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "chart.png")


if __name__ == "__main__":
    main()
