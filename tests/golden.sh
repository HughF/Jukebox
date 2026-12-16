#!/bin/sh
# Compare fw/core against juke.asm on every corpus scenario, then a random sweep.
#   tests/golden.sh [RANDOM_CASES]
set -e
cd "$(dirname "$0")/.."
make -s -C fw/test
fail=0
for f in tests/corpus/*.scn; do
    printf '%-32s ' "$(basename "$f")"
    python3 tools/golden/compare.py "$f" --ticks 60000 --mech side=1 || fail=1
done
python3 tools/golden/compare.py --random "${1:-10}" --ticks 30000 --seed 7 || fail=1
exit $fail
