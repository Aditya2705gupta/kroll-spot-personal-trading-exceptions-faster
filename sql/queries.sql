-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- Test quarter: Q3 2026 (1 Jul to 30 Sep). Synthetic data for one hedge-fund client.

-- name: flag_queue
-- The exception queue: every Q3 trade a rule flags, plus the top 5% by anomaly score (the screen's slider
-- picks how many of those to show). One drafted line per flag, built from the flag's own facts.
WITH q AS (
  SELECT t.*, t.trade_date::date AS d FROM trades t
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
), restricted AS (
  SELECT q.trade_id, 'restricted' AS rule,
         format('%s was on the restricted list (added %s, %s)', q.ticker, to_char(r.added_date::date, 'FMDD Mon YYYY'), lower(r.reason)) AS fact
  FROM q JOIN restricted_list r ON r.ticker = q.ticker
   AND q.d >= r.added_date::date AND (r.removed_date IS NULL OR q.d <= r.removed_date::date)
), no_preclear AS (
  SELECT q.trade_id, 'no_preclearance' AS rule,
         CASE WHEN last.valid_until IS NULL THEN 'no pre-clearance on file'
              ELSE format('pre-clearance expired %s', to_char(last.valid_until::date, 'FMDD Mon')) END AS fact
  FROM q
  JOIN employees e ON e.employee_id = q.employee_id AND e.access_person
  JOIN securities s ON s.ticker = q.ticker AND s.security_type IN ('equity', 'bond')
  LEFT JOIN LATERAL (
    SELECT max(p.valid_until) AS valid_until FROM preclearances p
    WHERE p.employee_id = q.employee_id AND p.ticker = q.ticker AND p.side = q.side AND p.approved
      AND p.request_date::date <= q.d
  ) last ON true
  WHERE NOT EXISTS (
    SELECT 1 FROM preclearances p
    WHERE p.employee_id = q.employee_id AND p.ticker = q.ticker AND p.side = q.side AND p.approved
      AND q.d BETWEEN p.request_date::date AND p.valid_until::date)
), blackout AS (
  SELECT DISTINCT ON (q.trade_id) q.trade_id, 'blackout' AS rule,
         CASE WHEN f.trade_date::date = q.d THEN format('same day as a fund %s in the same name', f.side)
              ELSE format('%s day%s %s a fund %s in the same name', abs(f.trade_date::date - q.d),
                          CASE WHEN abs(f.trade_date::date - q.d) = 1 THEN '' ELSE 's' END,
                          CASE WHEN f.trade_date::date > q.d THEN 'before' ELSE 'after' END, f.side) END AS fact
  FROM q JOIN fund_trades f ON f.ticker = q.ticker AND abs(f.trade_date::date - q.d) <= 7
  ORDER BY q.trade_id, abs(f.trade_date::date - q.d), (f.side = q.side) DESC
), hits AS (
  SELECT * FROM restricted UNION ALL SELECT * FROM no_preclear UNION ALL SELECT * FROM blackout
), per_trade AS (
  SELECT trade_id, string_agg(rule, ',' ORDER BY rule) AS rules, string_agg(fact, '; ' ORDER BY rule) AS facts
  FROM hits GROUP BY trade_id
)
SELECT q.trade_id, q.employee_id, e.dept, q.ticker, q.side, q.trade_date, q.trade_time,
       round(q.notional::numeric) AS notional,
       coalesce(h.rules, '') AS rules, a.pct AS anomaly_pct,
       l.trade_id IS NOT NULL AS true_exception, coalesce(l.exception_type, '') AS exception_type,
       format('%s %s %s %s on %s: %s.', q.employee_id, CASE q.side WHEN 'buy' THEN 'bought' ELSE 'sold' END,
              to_char(q.quantity, 'FM999,999,999'), q.ticker, to_char(q.d, 'FMDD Mon'),
              coalesce(h.facts, nullif(concat_ws(', ',
                CASE WHEN a.days_before_restricted < 30 THEN format('%s day%s before %s joined the restricted list', a.days_before_restricted, CASE WHEN a.days_before_restricted = 1 THEN '' ELSE 's' END, q.ticker) END,
                CASE WHEN a.size_ratio >= 2 THEN format('%sx their usual trade size', round(a.size_ratio::numeric, 1)) END,
                CASE WHEN a.first_in_name = 1 THEN 'their first trade in this name' END,
                CASE WHEN a.off_hours > 0 THEN format('placed at %s, outside market hours', q.trade_time) END,
                CASE WHEN a.days_to_fund <= 10 THEN format('%s day%s from a fund trade in the same name', a.days_to_fund, CASE WHEN a.days_to_fund = 1 THEN '' ELSE 's' END) END), ''),
                'an unusual mix of size and timing for this person')) AS draft
FROM q
JOIN employees e ON e.employee_id = q.employee_id
LEFT JOIN per_trade h ON h.trade_id = q.trade_id
LEFT JOIN anomaly_scores a ON a.trade_id = q.trade_id
LEFT JOIN review_labels l ON l.trade_id = q.trade_id
WHERE h.trade_id IS NOT NULL OR a.pct >= 0.95
ORDER BY (h.rules LIKE '%restricted%') DESC NULLS LAST, a.pct DESC;

-- name: test_summary
-- One row: the size of the quarter's test and what a manual sample (every 4th trade) would have caught.
WITH q AS (
  SELECT t.trade_id, t.employee_id, substring(t.trade_id FROM 2)::int AS n FROM trades t
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
), lab AS (SELECT l.* FROM review_labels l JOIN q USING (trade_id))
SELECT (SELECT count(*) FROM q) AS trades,
       (SELECT count(DISTINCT employee_id) FROM q) AS traders,
       (SELECT count(*) FROM employees WHERE access_person) AS access_persons,
       (SELECT count(*) FROM lab) AS true_exceptions,
       (SELECT count(*) FROM lab WHERE exception_type <> 'pre_deal_timing') AS rule_breaches,
       (SELECT count(*) FROM q WHERE n % (SELECT value FROM assumptions WHERE name = 'sample_every_nth') = 0) AS manual_sample,
       (SELECT count(*) FROM lab JOIN q USING (trade_id)
         WHERE exception_type <> 'pre_deal_timing' AND n % (SELECT value FROM assumptions WHERE name = 'sample_every_nth') = 0) AS manual_caught;

-- name: assumptions
SELECT name, value, note FROM assumptions ORDER BY name;

-- name: rule_precision
-- Per rule: flags, how many a reviewer confirms (the answer key), and precision. Same rules as flag_queue,
-- plus the anomaly flag at its default sensitivity (top 2% of the quarter's trades).
WITH q AS (
  SELECT t.*, t.trade_date::date AS d FROM trades t
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
), hits AS (
  SELECT q.trade_id, 'restricted' AS rule FROM q JOIN restricted_list r ON r.ticker = q.ticker
   AND q.d >= r.added_date::date AND (r.removed_date IS NULL OR q.d <= r.removed_date::date)
  UNION
  SELECT q.trade_id, 'no_preclearance' FROM q
  JOIN employees e ON e.employee_id = q.employee_id AND e.access_person
  JOIN securities s ON s.ticker = q.ticker AND s.security_type IN ('equity', 'bond')
  WHERE NOT EXISTS (SELECT 1 FROM preclearances p WHERE p.employee_id = q.employee_id AND p.ticker = q.ticker
    AND p.side = q.side AND p.approved AND q.d BETWEEN p.request_date::date AND p.valid_until::date)
  UNION
  SELECT q.trade_id, 'blackout' FROM q JOIN fund_trades f ON f.ticker = q.ticker AND abs(f.trade_date::date - q.d) <= 7
  UNION
  SELECT trade_id, 'anomaly_top_2pct' FROM anomaly_scores WHERE pct >= 0.98
)
SELECT h.rule, count(*) AS flags, count(l.trade_id) AS confirmed,
       round(count(l.trade_id)::numeric / count(*), 3) AS precision,
       count(*) FILTER (WHERE l.trade_id IS NOT NULL AND NOT EXISTS (
         SELECT 1 FROM hits o WHERE o.trade_id = h.trade_id AND o.rule <> h.rule)) AS only_this_rule_caught
FROM hits h LEFT JOIN review_labels l USING (trade_id)
GROUP BY h.rule ORDER BY precision DESC, flags DESC;

-- name: blackout_gap
-- Blackout flags by when the person traded relative to the fund and on which side: where the rule's noise is.
WITH b AS (
  SELECT DISTINCT ON (t.trade_id) t.trade_id, f.trade_date::date - t.trade_date::date AS gap, f.side = t.side AS same_side
  FROM trades t JOIN fund_trades f ON f.ticker = t.ticker AND abs(f.trade_date::date - t.trade_date::date) <= 7
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
  ORDER BY t.trade_id, abs(f.trade_date::date - t.trade_date::date), (f.side = t.side) DESC
)
SELECT CASE WHEN gap > 0 AND same_side THEN 'same side, before the fund'
            WHEN gap > 0 THEN 'opposite side, before the fund'
            ELSE 'on or after the fund trade' END AS pattern,
       count(*) AS flags, count(l.trade_id) AS confirmed,
       round(count(l.trade_id)::numeric / count(*), 3) AS precision,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS share_of_flags_pct
FROM b LEFT JOIN review_labels l USING (trade_id)
GROUP BY 1 ORDER BY precision DESC;

-- name: exceptions_by_dept
-- Confirmed exceptions per department, per 100 trades, ranked.
WITH q AS (
  SELECT t.trade_id, e.dept FROM trades t JOIN employees e USING (employee_id)
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT q.dept, count(*) AS trades, count(l.trade_id) AS exceptions,
       round(100.0 * count(l.trade_id) / count(*), 2) AS per_100_trades,
       RANK() OVER (ORDER BY count(l.trade_id)::numeric / count(*) DESC) AS rank
FROM q LEFT JOIN review_labels l USING (trade_id)
GROUP BY q.dept ORDER BY rank, q.dept;

-- name: monthly_trend
-- Trades and confirmed exceptions by month of the quarter, change vs the month before and the running total.
WITH m AS (
  SELECT date_trunc('month', t.trade_date::date)::date AS month, count(*) AS trades, count(l.trade_id) AS exceptions
  FROM trades t LEFT JOIN review_labels l USING (trade_id)
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
  GROUP BY 1
)
SELECT month, trades, exceptions,
       exceptions - LAG(exceptions) OVER (ORDER BY month) AS change_vs_last_month,
       SUM(exceptions) OVER (ORDER BY month) AS running_exceptions
FROM m ORDER BY month;

-- name: repeat_traders
-- People with at least one confirmed exception this quarter, most exceptions first: who the CCO talks to first.
WITH q AS (
  SELECT t.trade_id, t.employee_id FROM trades t
  WHERE t.trade_date::date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
), per AS (
  SELECT q.employee_id, count(*) AS trades, count(l.trade_id) AS exceptions,
         string_agg(DISTINCT l.exception_type, ', ') AS types
  FROM q LEFT JOIN review_labels l USING (trade_id) GROUP BY q.employee_id
)
SELECT p.employee_id, e.dept, p.trades, p.exceptions, p.types,
       DENSE_RANK() OVER (ORDER BY p.exceptions DESC) AS rank
FROM per p JOIN employees e USING (employee_id)
WHERE p.exceptions >= 1
ORDER BY rank, p.employee_id;
