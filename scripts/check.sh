#!/bin/bash
set -euo pipefail

quick=0
if [ "${1:-}" = "--quick" ]; then
  quick=1
fi
repo="$(cd "$(dirname "$0")/.." && pwd)"
if [ -n "${FORMAL_VERIFY_SKILL_DIR:-}" ]; then
  skill="$FORMAL_VERIFY_SKILL_DIR"
elif [ -d "$HOME/.omp/agent/skills/formal-verify" ]; then
  skill="$HOME/.omp/agent/skills/formal-verify"
else
  skill="$HOME/.claude/plugins/cache/agent-formal-verify/agent-formal-verify/0.4.3/skills/formal-verify"
fi
build="${BUILD_DIR:-${TMPDIR:-/tmp}/militarydroneadapt-build}"
flash_dir="${FLASH_OUT_DIR:-$repo/logs/firmware}"
edge_board="${EDGE_FQBN:-esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc}"
control_board="${CONTROL_FQBN:-esp32:esp32:esp32s3:USBMode=hwcdc,CDCOnBoot=cdc}"

if [ -z "${JAVA:-}" ] && [ -x /opt/homebrew/opt/openjdk/bin/java ]; then
  export JAVA=/opt/homebrew/opt/openjdk/bin/java
fi

echo "== core compiles on the host"
for source in "$repo"/firmware/core/src/*.cpp; do
  clang++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only "$source"
done

echo "== knob voltage and screen hold laws reject their planted bugs"
python3 "$repo/scripts/plant_bugs.py" "$repo/firmware/core/operator_input.mutations" \
  "$repo/firmware/core/src" operator_input.cpp | grep -E "^(MISSED|UNCOVERED|SUMMARY|UNAVAILABLE|FAIL)"

echo "== voltage, wind and fuel scale laws reject their planted bugs"
python3 "$repo/scripts/plant_bugs.py" "$repo/firmware/core/stand_sensors.mutations" \
  "$repo/firmware/core/src" stand_sensors.cpp | grep -E "^(MISSED|UNCOVERED|SUMMARY|UNAVAILABLE|FAIL)"

mkdir -p "$flash_dir/edge" "$flash_dir/control"

echo "== edge firmware builds"
arduino-cli compile --fqbn "$edge_board" --library "$repo/firmware/core" \
  --build-path "$build/edge" --warnings all "$repo/firmware/edge" | tail -n 2
cp "$build/edge"/edge.ino*.bin "$flash_dir/edge/"

echo "== control firmware builds"
arduino-cli compile --fqbn "$control_board" --library "$repo/firmware/core" \
  --build-path "$build/control" --warnings all "$repo/firmware/control" | tail -n 2
cp "$build/control"/control.ino*.bin "$flash_dir/control/"
echo "== replacement wiring diagrams compose"
python3 "$repo/docs/step-cards/tools/compose.py" "$repo/docs/step-cards/layouts/R1B.json" /dev/null
python3 "$repo/docs/step-cards/tools/compose.py" "$repo/docs/step-cards/layouts/F2B.json" /dev/null

echo "== panel program compiles"
python3 -m py_compile "$repo/scripts/stand.py" "$repo/scripts/stand_web.py" "$repo/scripts/stand_view.py" \
  "$repo/scripts/plant_bugs.py"

echo "== dashboard type-checks and builds"
if [ ! -d "$repo/dashboard/node_modules" ]; then
  (cd "$repo/dashboard" && npm ci --ignore-scripts --no-audit --no-fund | tail -n 1)
fi
(cd "$repo/dashboard" && npm run build --silent 2>&1 | grep -E "error|built in")

if [ "$quick" -eq 0 ]; then
  echo "== models"
  for model in EdgeSafety Link Operator Thermo; do
    bash "$skill/scripts/tlc-matrix.sh" "$repo/tla/$model.matrix" | grep -E "^(PASS|FAIL|SUMMARY|UNAVAILABLE)"
    python3 "$skill/scripts/mutate.py" "$repo/tla/$model.mutations" | grep -E "^(MISSED|UNCOVERED|SUMMARY|UNAVAILABLE)"
  done
fi

echo "== all checks passed"
