#!/bin/bash
# Runs every test, several files at once. No board needed: the meter's own code is tested in the
# emulator, for which it takes PlatformIO.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

pio="$ROOT/.venv/bin/pio"
[ -x "$pio" ] || pio=pio
(cd "$ROOT/firmware" && "$pio" run -e emulator -e emulator-s3 -s 2>"$TMP/build") || {
  cat "$TMP/build"
  exit 1
}

# The feeder runs on the Python that comes with macOS, which is older than most.
pids=()
names=()
for python in /usr/bin/python3 python3; do
  version="$("$python" -c 'import platform; print(platform.python_version())')"
  [[ "${names[*]-}" == *"$version"* ]] && continue # the same one again
  for file in "$ROOT"/tests/test_*.py; do
    name="$(basename "$file" .py) ($version)"
    "$python" -B "$file" >"$TMP/$name" 2>&1 &
    pids+=($!)
    names+=("$name")
  done
done

status=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then
    printf '%-26s %s\n' "${names[$i]}" "$(grep '^Ran ' "$TMP/${names[$i]}")"
  else
    status=1
    printf '%-26s FAILED\n' "${names[$i]}"
    cat "$TMP/${names[$i]}"
  fi
done
exit $status
