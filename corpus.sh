#!/bin/sh
set -eu
export LC_ALL=C
dir=${1:-/usr/share/unicode}
for f in "$dir"/Unihan_*.txt.bz2; do bzcat "$f"; done | awk -F '\t' '/^U\+/ && NF==3 {print}' | sort -u | awk 'NR<=1000000 {print} END{if(NR<1000000)exit 1}'
