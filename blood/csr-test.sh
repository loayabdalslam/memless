#!/bin/sh
set -eu
b=${1:-./engine}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf "0 1 1 0\n1 2 1 0\n2 3 1 0\n0 9 2 6\n" > "$tmp/edges"
f=$tmp/graph
"$b" csr build "$tmp/edges" "$f"
test "$("$b" csr ram "$f" 0 3)" = '[1,9]'
test "$("$b" csr disk "$f" 0 3)" = '[1,9]'
test "$("$b" csr disk "$f" 0 6)" = '[1]'
test "$("$b" csr path "$f" 0 6 3)" = '[0,1,2,3]'
test "$("$b" csr bfs "$f" 0 6 2)" = '[0,1,2]'
if [ -n "${2:-}" ]; then
 awk -F '\t' '$1!=prev {s++; prev=$1} {print s-1,NR-1,0,0}' "$2" > "$tmp/edges"
 "$b" csr build "$tmp/edges" "$tmp/million"
 for i in 0 1 44 811 5021 12345 20000; do
  test "$("$b" csr ram "$tmp/million" "$i" 0)" = "$("$b" csr disk "$tmp/million" "$i" 0)"
 done
fi
echo 'CSR checks passed'
