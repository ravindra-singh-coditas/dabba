#!/bin/sh
# Run every test file at the same time, each with its own database. Usage: scripts/test.sh [core day money ...]
cd "$(dirname "$0")/../backend" || exit 1
names=${*:-$(ls tests/test_*.py | sed 's/.*test_//; s/\.py//' | grep -v load)}
out=$(mktemp -d); pids=
for n in $names; do
  DABBA_TEST_DB="dabba_t_$n" uv run pytest "tests/test_$n.py" --tb=short -W ignore >"$out/$n" 2>&1 & pids="$pids $!:$n"
done
bad=0
for p in $pids; do
  wait "${p%%:*}" || { bad=1; cat "$out/${p#*:}"; }
  echo "${p#*:}: $(tail -1 "$out/${p#*:}")"
done
exit $bad
