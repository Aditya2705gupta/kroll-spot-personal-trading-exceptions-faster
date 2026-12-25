# A quarterly personal-trading test in 12 analyst hours instead of 33

An independent project on **Kroll**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Kroll.

**Live prototype:** https://kroll-spot-personal-trading-excepti.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

> Synthetic data, generated to match public facts. Findings are illustrative, not the company's real numbers.

![Analyst hours and true exceptions caught, manual sample against the engine](report/chart.png)

## Problem

Kroll's Mumbai Compliance Consulting analysts support SEC compliance work for hedge funds, PE funds and
broker-dealers: annual reviews, mock exams, Form ADV/PF filings and personal-trading monitoring. The posting asks
them to "analyze large data sets and identify trends, exceptions, and potential compliance risks", and names the
platforms the exports come from: StarCompliance, Comply, Schwab Compliance Technologies, Global Relay, Smarsh and
MyComplianceOffice ([Kroll careers, job 21015423](https://careers.kroll.com/en/job/mumbai/analyst-compliance-consulting/21015423)).

When that exception-hunting is done by hand, an analyst checks a sample of trades, most of the quarter is never
tested, and the fund's compliance officer gets exception codes weeks later instead of reasons.

## The customer

Two people, one test:

1. **The fund's chief compliance officer** has to explain every personal-trading exception before an SEC exam.
   Their journey: hand over the platform export → wait for the test → receive a list of codes → chase the
   analyst for what each one means → write it up for the exam file. The pain sits in the last two steps.
2. **The Kroll analyst** receives the export, checks trades one by one against the pre-clearance log, the
   restricted list and the fund's blotter, and writes each exception up from scratch.

RESEARCH.md found no public client reviews of Kroll's compliance services, so there are no customer quotes here.
The only review corpus is Glassdoor employee reviews, whose most common complaint is "long hours as in any
consulting business" ([Glassdoor](https://www.glassdoor.co.in/Reviews/Kroll-Reviews-E14393.htm?sort.ascending=false&sort.sortType=RD)):
hours are the analyst's pain too.

## Product thinking

- **Why this first:** personal-trading testing is rules-based and high-volume, so it is the easiest compliance
  test to semi-automate credibly. Gifts and entertainment and e-communications review need judgement on text.
- **Success metric:** analyst hours per client quarterly test. **Guardrail:** true exceptions caught, against the
  manual sample in shadow mode. The engine must never find fewer.
- **Smallest version worth shipping:** three rules, one anomaly flag, a queue where a person confirms or clears
  every flag, and a drafted line per exception. Nothing goes to the client unconfirmed.
- **Trade-off:** testing every trade surfaces borderline flags a sample never saw, so precision matters more than
  recall. The anomaly flag defaults to the top 2% of trades and is labelled "review", never "exception".
- **What to test next:** shadow mode on 2–3 real clients for one quarter, then the blackout split below.

## Business questions

- How many analyst hours does one client's quarterly personal-trading test take, manual sample vs engine?
- How many of the true exceptions does each approach catch?
- Which rule creates the review load, and can it be tightened without losing exceptions?
- Does an anomaly model on trade timing find exceptions the rules can't, better than a simple size rule?

## Findings

One synthetic hedge-fund client, Q3 2026: 1,505 trades by 215 people, 33 planted exceptions.

1. **33.4 → 12.3 analyst hours** for the quarterly test (every 4th trade by hand vs every trade by the engine,
   every flag confirmed by a person). About 21 hours saved per client quarter, ₹21,100 at an assumed ₹1,000 an hour.
2. **31 of 33 true exceptions caught by the engine; 7 by the sample.** The sample checks 376 trades and can only
   find what falls inside it.
3. **68 flags to review, 45.6% of them true exceptions.** Missing pre-clearance and restricted-list flags were
   100% precise; the 7-day blackout rule was 26.7% (8 of 30).
4. **The blackout noise is in one pattern.** Same-side trades before a fund trade: 7 of 11 real. Opposite side or
   after the fund: 1 of 19.
5. **The anomaly flag finds what no rule sees.** 4 large first trades placed days before the name joined the
   restricted list were caught only by it. At 31 flags (top 2%) the IsolationForest finds 4 of the 6 pre-deal
   trades and the size-only baseline 3; at the top 5% the model finds 6, the baseline still 3.

## Recommendations

1. **Run the three rules on every trade in each client's export before any sampling.** Owner: the Mumbai
   Compliance Consulting team lead. Expected impact here: about 21 hours saved per client quarter and 4x the
   exceptions found. Test: shadow mode for one quarter on 2–3 clients, usual sample and engine side by side.
2. **Split the blackout rule**: same side before the fund trade goes to the queue, the rest to a weekly digest.
   Here that removes 19 flags (about 1.6 review hours) and moves 1 confirmed exception to the digest. Owner: the
   engagement manager who agrees the test plan with the client's CCO. Test: two quarters of digest vs queue.
3. **Keep the anomaly flag at the top 2% and labelled "review".** Owner: the analyst confirming flags. Test: track
   the share of anomaly flags confirmed each quarter; widen it only while that stays above about 1 in 5.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `flag_queue` | The rules engine in SQL: restricted list, missing pre-clearance (LATERAL join), 7-day blackout (DISTINCT ON), anomaly join, the drafted line | 95 |
| `test_summary` | Trades in the quarter, the every-4th-trade sample and what it catches | 1 |
| `assumptions` | Minutes per task behind the hours estimate | 9 |
| `rule_precision` | Flags, confirmed and precision per rule, and what only that rule caught | 4 |
| `blackout_gap` | Blackout flags by side and timing, with share of flags (window SUM) | 3 |
| `exceptions_by_dept` | Confirmed exceptions per 100 trades by department, RANK | 7 |
| `monthly_trend` | Exceptions by month, LAG vs last month, running total | 3 |
| `repeat_traders` | People with confirmed exceptions, DENSE_RANK by count | 30 |

## Walkthrough

1. **Client view** (default): the phone shows Kroll's client portal. Tap "Open test results": the whole quarter is
   tested and 31 exceptions are listed. Tap the first one to read its one-line explanation, then "Accept
   explanation".
2. Tap **"Today"**, then "See results so far": the same quarter as a sample in progress, 7 bare codes.
3. Flip the switch to the **Kroll team view**. Drag the anomaly slider and turn rules on and off: the flags, the
   hours, the catch rate and the queue recompute. Confirm or clear a flag.
4. **Check the numbers** links each figure to its SQL lines and CSV files. "Guide me" walks all of this.

## Tested with

`pytest` (12 tests, run by `./check.sh`), three scenarios that differ from the main data:

1. **Restricted name removed mid-quarter:** the trade before removal is flagged, the one after is not. Pass.
2. **Pre-clearance scope:** an ETF trade and a non-access employee's equity trade without pre-clearance are not
   flagged; an access person's equity trade is, and so is a trade one day after its pre-clearance expired. Pass.
3. **Blackout edge and empty quarter:** 7 days from a fund trade is flagged, 8 days is not; a quarter with no
   trades gives zero flags and the hours model still returns setup plus report time. Pass.

Also: the SQL and pandas engines flag exactly the same trades on the full data, every drafted line starts with the
person, side, quantity, ticker and date, and the model beats the size baseline at the top 2%.

## How I used AI

Claude wrote the first versions of the data generator, the SQL, the model, the page and this README. I checked
the rule logic with the three hand-built scenarios above and the SQL-vs-pandas test, and read the drafted lines
row by row. One correction: the first drafts said "0 days before a fund buy" and "1 days before EQ067 joined the
restricted list"; I changed the SQL to say "same day as" and to pluralise properly. The drafted explanations
themselves are a SQL template, not a language model (see Decisions).

## Decisions

- **Synthetic data, one client, one quarter.** Personal-trading records are private; Form 4 filings were blocked
  for this scraper. The planted exceptions are the answer key in `data/review_labels.csv`.
- **Manual baseline = every 4th trade.** A systematic sample is simple to reproduce in SQL; the real sample rate
  varies by client and is an assumption.
- **Minutes per task** (4 min per sampled trade, 20 min per manual write-up, 5 min per flag, 5 min per drafted line,
  3 h report) and **₹1,000 an analyst hour** are my assumptions, kept in `data/assumptions.csv` and used by both
  `analysis.py` and the page.
- **Blackout window 7 calendar days either side** of a fund trade, a common Code of Ethics setting; not taken
  from any Kroll client.
- **Template explanations instead of an LLM.** The build had no model access, and a template filled from the
  flag's facts can't state something untrue. An LLM rewrite for tone is a next step, with the analyst still
  editing every line.
- **Font:** Figtree (design master default). I had no web access to check the font on Kroll's website.
- **Client view uses a phone mock** of a Kroll client portal, as the page layout asks; Kroll lists a Compliance
  Portal on its tools page, but I have not seen its screens, so the layout is mine.

## Limitations

- Synthetic data: the exceptions were planted, so the catch rates show the method works on cases I designed. Real
  exports will be messier (ticker mapping, share classes, late pre-clearance records).
- The hours are an estimate from assumed minutes per task, not timed work.
- Six pre-deal cases are too few to quote a stable precision for the anomaly model.
- There was no phone walk-through: Kroll is a services firm with no consumer app, and no public client reviews
  exist, so the customer journey comes from the job posting only.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed) and scores Q3 with model.py
python helpers.py               # loads the CSVs into Postgres and runs every query in sql/queries.sql
python -m pytest -q
python analysis.py              # prints every number above and draws report/chart.png
```
