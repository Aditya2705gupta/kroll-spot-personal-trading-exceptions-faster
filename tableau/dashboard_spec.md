# Tableau dashboard spec: personal-trading exception screen

Aditya publishes this on Tableau Public from the extracts in `data/`. Until then the README shows
`report/chart.png`.

## Data source
- `trades.csv` (one row per employee trade) as the base table.
- Left join `employees.csv` on `employee_id`, `securities.csv` on `ticker`, `anomaly_scores.csv` on `trade_id`,
  `review_labels.csv` on `trade_id`.
- Export the `flag_queue` query result as `flags.csv` (`python -c "from helpers import run; run('flag_queue').to_csv('tableau/flags.csv', index=False)"`)
  and join it on `trade_id` for the rule flags and the drafted line.
- Filter: `trade_date` between 1 Jul 2026 and 30 Sep 2026.
- Calculated fields:
  - `Flagged` = `NOT ISNULL([rules]) AND [rules] <> ""` OR `[pct] >= 1 - [Anomaly top %] / 100`
  - `True exception` = `NOT ISNULL([exception_type])`
  - `In manual sample` = `INT(MID([trade_id], 2)) % 4 = 0`
  - Parameter `Anomaly top %`: float, 0 to 5, step 0.5, default 2.

## Sheets
1. **KPI band**: text tiles. Trades tested (COUNTD trade_id), Flags (SUM Flagged), True exceptions caught
   (Flagged AND True exception), Precision (caught / flags).
2. **Exceptions by rule**: horizontal bar. Rows `rules` (split on comma), columns COUNT trade_id, colour
   `True exception` (grey cleared, navy confirmed).
3. **Anomaly score vs size**: scatter. Columns `size_ratio` (log axis), rows `score`, colour `exception_type`,
   reference line at the `Anomaly top %` cutoff.
4. **Exception queue**: table. `trade_id`, `employee_id`, `dept`, `ticker`, `trade_date`, `rules`, `draft`.
   Filter Flagged = true. Sort by rules then score.
5. **Manual sample vs engine**: bar. Two bars: true exceptions in the manual sample vs caught by the engine.

## Dashboard layout
- Top: the KPI band, with the one number "Analyst hours: manual vs engine" from `analysis.py` as a text tile.
- Middle left: Exceptions by rule. Middle right: Anomaly score vs size.
- Bottom: the exception queue, full width.
- Right rail: the `Anomaly top %` parameter control and a `dept` filter applied to all sheets.

## Click steps
1. Connect to Text file → `data/trades.csv`; add the joins above in the data source pane.
2. Create the parameter and calculated fields.
3. Build the five sheets as listed; set the colour palette to two colours (grey `#a4b0bc`, navy `#14487f`).
4. New dashboard, 1200 × 900, tiled. Drag sheets into the layout above; show the parameter control.
5. Add a dashboard action: selecting a bar in "Exceptions by rule" filters the queue.
6. Publish to Tableau Public; paste the link below.

## Published link
Not published yet.
