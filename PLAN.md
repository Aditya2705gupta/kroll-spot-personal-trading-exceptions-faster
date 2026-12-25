# Plan: spot personal-trading exceptions faster

## Who uses it
- **Kroll analyst** (FSCR Compliance Consulting, Mumbai support team) who runs a fund client's quarterly
  personal-trading / Code of Ethics test from platform exports (StarCompliance, MyComplianceOffice and the like).
- **The client fund's chief compliance officer**, who has to explain every exception before an SEC exam.

## The one question
How many analyst hours does one client's quarterly personal-trading test take, and how many of the true
exceptions does it catch, when a rules engine plus an anomaly flag tests every trade instead of a hand-checked
sample?

## Data model (synthetic, one hedge-fund client, Apr–Sep 2026; Q3 is the test quarter)
| File | Grain | Columns |
|---|---|---|
| employees.csv | employee | employee_id, dept, access_person |
| securities.csv | security | ticker, security_type (equity, bond, etf, mutual_fund), sector |
| restricted_list.csv | listing | ticker, added_date, removed_date, reason |
| preclearances.csv | request | preclear_id, employee_id, ticker, side, request_date, valid_until, approved |
| fund_trades.csv | fund order | fund_trade_id, ticker, side, trade_date |
| trades.csv | employee trade | trade_id, employee_id, ticker, side, trade_date, trade_time, quantity, price, notional |
| review_labels.csv | true exception | trade_id, exception_type (the answer key a reviewer would reach) |
| anomaly_scores.csv | Q3 trade | model score, percentile and the timing features behind it |
| assumptions.csv | assumption | the minutes-per-task and cost figures behind the hours estimate |
| run_info.csv | export | client, quarter, fetched_at (date of the synthetic export) |

## Analysis
- **Rules engine** (Python `rules.py`, mirrored in SQL `flag_queue`): restricted-list trade, missing
  pre-clearance (access persons, non-exempt products only), trade within 7 days of a fund trade in the same name
  (blackout). A test checks the SQL and Python engines flag the same trades.
- **ML** (`model.py`): IsolationForest on trade-timing features (hour of day, size vs the employee's usual size,
  first trade in that name, days to the nearest fund trade, days before the name joined the restricted list).
  Fit on Q2, scored on Q3 (time split). Baseline: flag the largest trades vs the employee's own median, same
  number of flags. Metric: how many of the rule-invisible "pre-deal" trades land in the flags.
- **SQL (8 queries)**: flag_queue, test_summary, rule_precision, hours_per_test, exceptions_by_dept,
  monthly_trend, repeat_traders, blackout_gap, assumptions.
- **Business case** (`analysis.py`): hours per quarterly test, manual (every 4th trade checked by hand) vs
  engine (every flag confirmed by a human), in hours and rupees at an assumed cost per hour.
- **Drafted explanation**: SQL fills a one-line draft per flag from the flag's own facts; the analyst edits it.

## Prototype screen
One page. Top: Today/Fix flowchart. Customer view: phone with a Kroll-style client portal where the CCO opens the
Q3 test, reads each exception with its one-line explanation and accepts it (Today: a sampling status and bare
exception codes). Team view: the analyst's exception queue with rule filters and an anomaly-sensitivity slider
that recompute flags, precision, true exceptions caught and hours; Confirm/Clear per flag; "Check the numbers".

## Three test scenarios that differ from the main data
1. A name removed from the restricted list mid-quarter: the trade after removal is not flagged, the one before is.
2. An ETF trade and a non-access employee's equity trade with no pre-clearance are not flagged; an access
   person's equity trade is. A trade one day after the pre-clearance expired is flagged.
3. Blackout edge: a trade 7 days from a fund trade is flagged, 8 days is not. An empty quarter gives zero flags
   and the hours model still returns a number.

## Headline number
Analyst hours to complete one client's quarterly personal-trading test, manual sample vs engine, with true
exceptions caught by each (filled from `analysis.py` output).
