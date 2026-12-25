#!/usr/bin/env bash
# Smoke test: must pass before the project goes to Aditya for review. Prints the first failure and exits 1.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
fail() { echo "CHECK FAILED: $1"; exit 1; }

[ -f PLAN.md ] || fail "PLAN.md is missing"
"$PY" generate_dataset.py >/dev/null || fail "generate_dataset.py crashed"
"$PY" -m pytest -q tests >/tmp/check-pytest.$$ 2>&1 || { tail -5 /tmp/check-pytest.$$; fail "tests failed"; }
grep -q " skipped" /tmp/check-pytest.$$ && fail "a test was skipped (is DATABASE_URL set in .env?)"
"$PY" helpers.py >/dev/null || fail "helpers.py could not load data or run the SQL on Neon"

"$PY" - <<'PY' || fail "project.json is incomplete"
import json, sys
p = json.load(open("project.json"))
left = [k for k, v in {**p, **p["intro"], **p["dataSource"]}.items() if isinstance(v, str) and v.startswith("REPLACE:")]
if left: sys.exit(f"fill in: {', '.join(left)}")
if p["track"] not in ("product", "data"): sys.exit('track must be "product" or "data"')
if p["dataSource"]["kind"] not in ("live", "api", "kaggle", "synthetic"): sys.exit("dataSource.kind must be live, api, kaggle or synthetic")
if len(p["pitch"].split()) > 40: sys.exit("pitch is over 40 words")
PY
track=$("$PY" -c 'import json; print(json.load(open("project.json"))["track"])')
teardown=$("$PY" -c 'import json; print(json.load(open("project.json"))["teardown"])')
source_kind=$("$PY" -c 'import json; print(json.load(open("project.json"))["dataSource"]["kind"])')

# Raw phone screens can show Aditya's personal details: they must never be in the repo.
git ls-files research/screens 2>/dev/null | grep -q . && fail "research/screens/ is in git; remove it (only cropped copies in report/screens/)"
if [ "$track" = product ]; then
  report=report/deck.html
  if [ "$teardown" = phone ]; then
    [ -f research/teardown.md ] || fail "research/teardown.md is missing (the walk through the app)"
    grep -q 'Personal details removed: yes' research/teardown.md || fail "research/teardown.md must end with 'Personal details removed: yes'"
  fi
else
  report=report/report.html
  [ -f api/data.py ] || fail "api/data.py is missing"
  if [ "$source_kind" = live ] || [ "$source_kind" = api ]; then
    grep -q 'TEMPLATE: replace' scraper/scrape.py && fail "scraper/scrape.py is still the template"
    ls data/live/*.csv >/dev/null 2>&1 || fail "no data/live/*.csv (run the scraper)"
    for f in data/live/*.csv; do head -1 "$f" | grep -q 'fetched_at' || fail "$f has no fetched_at column"; done
  fi
  "$PY" helpers.py --snapshot app/data.json || fail "could not write app/data.json (what /api/data returns)"
fi

left=""
grep -q 'REPLACE:' README.md && left="$left README.md"   # {{LIVE_URL}} stays: deploy fills it
for f in app/index.html "$report"; do grep -qE 'REPLACE:|\{\{[A-Z_]+\}\}' "$f" && left="$left $f"; done
[ -z "$left" ] || fail "placeholders left in:$left"
grep -q 'The prototype: one screen' app/index.html && fail "the prototype in app/index.html is still the empty template"
# "Prototype page layout" in workflow/claude/build_project.md: the parts a visitor must always find.
for part in 'class="flow"' 'Live prototype' 'role="switch"' 'data-theme' 'Check the numbers' 'sql/queries.sql#L' 'data/[a-z0-9_]*\.csv' 'id="g-start"' 'src="guide.js"' 'Guide.init'; do
  grep -q "$part" app/index.html || fail "app/index.html is missing part of the page layout: $part (see \"Prototype page layout\" in build_project.md)"
done
[ -f app/guide.js ] || fail "app/guide.js is missing: copy it from templates/project/app/"
grep -q 'steps: \[\]' app/index.html && fail "the step-by-step guide has no steps: fill in Guide.init in app/index.html (item 8 of \"Prototype page layout\")"

cp project.json app/project.json
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$chrome" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="$PWD/report/report.pdf" "file://$PWD/$report" 2>/dev/null
[ -s report/report.pdf ] || fail "report/report.pdf was not created"

# The prototype in a real browser: serve app/ locally and open it at a real desktop (1280px) and phone (360px)
# size with automation/tools/browser-check.mjs. It saves .check/desktop.png and .check/mobile.png (open and
# look at them) and fails on JavaScript errors or a page wider than the screen. Skipped outside automation/.
tool="$(cd ../.. 2>/dev/null && pwd)/tools/browser-check.mjs"
if [ -f "$tool" ]; then
  mkdir -p .check
  port=$(( 8700 + RANDOM % 1000 ))
  "$PY" -m http.server "$port" --bind 127.0.0.1 --directory app >/dev/null 2>&1 &
  server=$!
  trap 'kill $server 2>/dev/null' EXIT
  for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -o /dev/null "http://127.0.0.1:$port/" && break; sleep 0.3; done
  result=$(node "$tool" "http://127.0.0.1:$port/" "$PWD/.check" 2>&1) || { kill $server 2>/dev/null; fail "prototype in the browser: $result"; }
  # The step-by-step guide, walked end to end as a visitor would (item 8 of "Prototype page layout").
  result=$(node "$(dirname "$tool")/guide-test.mjs" "http://127.0.0.1:$port/" 2>&1) || { kill $server 2>/dev/null; fail "step-by-step guide: $result"; }
  kill $server 2>/dev/null
else
  echo "note: browser check skipped (automation/tools/browser-check.mjs not found)"
fi
echo "CHECK PASSED"
