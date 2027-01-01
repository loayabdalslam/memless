#!/bin/sh
set -eu
bin=${1:-./memless}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
db=$tmp/main
other=$tmp/branch
"$bin" "$db" remember 'لؤي في الإسكندرية'
test "$("$bin" "$db" ask 'لؤي؟')" = 'لؤي في الإسكندرية'
"$bin" "$db" link A B
"$bin" "$db" fork "$other"
"$bin" "$other" link B C
"$bin" "$db" merge "$other"
test "$("$bin" "$db" path A C)" = 'A -> B -> C'
"$bin" "$db" unlink B C
if "$bin" "$db" path A C; then exit 1; fi
test "$("$bin" "$db" at 3 path A C)" = 'A -> B -> C'
if "$bin" "$db" merge "$other"; then exit 1; fi
if "$bin" "$db" fork "$other"; then exit 1; fi
printf '["A"]' | REQUEST_METHOD=POST PATH_INFO=/neighbors CONTENT_TYPE=application/json "$bin" "$db" cgi | grep -F '{"result":"B"}'
"$bin" "$db" mcp > "$tmp/results" <<'JSON'
{"id":0,"method":"initialize"}
{"method":"notifications/initialized"}
{"id":1,"method":"tools/list"}
{"id":2,"method":"tools/call","params":{"name":"remember","arguments":{"text":"red planet"}}}
{"id":3,"method":"tools/call","params":{"name":"ask","arguments":{"text":"red"}}}
{"id":4,"method":"tools/call","params":{"name":"unlink","arguments":{"source":"A","target":"B"}}}
{"id":5,"method":"tools/call","params":{"name":"neighbors","arguments":{"text":"A"}}}
JSON
test "$(wc -l < "$tmp/results")" -eq 6
grep -F '"text":"red planet"' "$tmp/results"
tail -1 "$tmp/results" | grep -F '"text":""'
test "$("$bin" "$db" vector 'red planet')" = 'red planet'
printf 'broken' > "$db"
if "$bin" "$db" remember bad; then exit 1; fi
test "$(cat "$db")" = broken
echo 'smoke passed'
