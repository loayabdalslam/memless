#!/bin/sh
set -eu
bin=${1:-./engine}
tmp=$(mktemp -d)
"$bin" http 18975 "$tmp/test.db" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; rm -rf "$tmp"' EXIT
sleep .3
kill -0 "$pid"
url=http://127.0.0.1:18975
curl -fsS --max-time 3 "$url/health" | grep -F '"ok"'
curl -fsS --max-time 3 -H 'Content-Type: application/json' -d '{"text":"BillingService uses Stripe."}' "$url/remember" | grep -F '"edges_created":1'
curl -fsS --max-time 3 -H 'Content-Type: application/json' -d '{"question":"What does BillingService use?"}' "$url/ask" | grep -F Stripe
curl -fsS --max-time 3 -H 'Content-Type: application/json' -d '{"text":"أحمد يعمل في شركة النيل."}' "$url/remember" | grep -F '"stored":true'
curl -fsS --max-time 3 -H 'Content-Type: application/json' -d '{"question":"أحمد"}' "$url/ask" | grep -F النيل
echo 'HTTP checks passed'
