#!/bin/bash
# Puts Pipnik on this Mac, or brings it up to date. host/installer.py says what that means.
# `pipnik uninstall` takes it off again.
set -uo pipefail

if [ "$(uname)" != Darwin ]; then
  echo "So far, Pipnik only runs on a Mac."
  exit 1
fi
if [ "$(id -u)" = 0 ]; then
  echo "Run this as yourself, without sudo. Pipnik is for one user, not for the whole Mac."
  exit 1
fi
for python in /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 "$(command -v python3)"; do
  # Without Apple's developer tools, the first one is no Python but an offer to install them.
  [ "$python" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1 && continue
  [ -x "$python" ] && "$python" -c 'import sys; sys.exit(sys.version_info < (3, 9))' &&
    exec "$python" "$(dirname "$0")/host/pipnik.py" install "$@"
done
echo "Pipnik needs Python 3.9 or later. Apple's developer tools have it: xcode-select --install"
exit 1
