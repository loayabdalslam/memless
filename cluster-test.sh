#!/bin/sh
set -eu
bin=${1:-./engine}
dir=$(mktemp -d)
pids=""
cleanup() {
 for p in $pids; do kill "$p" 2>/dev/null || true; done
 wait || true
 rm -rf "$dir"
}
trap cleanup EXIT
for port in 18971 18972 18973; do
 "$bin" node "$port" "$dir/$port.db" &
 pids="$pids $!"
done
sleep 0.3
for p in $pids; do kill -0 "$p"; done
rpc() { "$bin" cluster 18971,18972,18973 "$@"; }
test "$(rpc 2 link alpha 10 42)" = 'acks=2'
test "$(rpc 2 link beta 10 99)" = 'acks=2'
test "$(rpc 2 neighbors alpha 10)" = 42
test "$(rpc 2 neighbors beta 10)" = 99
test "$(grep -l alpha "$dir"/*.db|wc -l)" -eq 2
test "$(rpc 3 link gamma 50 51)" = 'acks=3'
set -- $pids
kill "$1"
wait "$1" || true
test "$(rpc 3 neighbors gamma 50)" = 51
if rpc 3 link gamma 50 52; then exit 1; fi
echo 'replication, isolation, failover and missing ACK checks passed'
