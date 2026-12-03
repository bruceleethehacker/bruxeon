#!/usr/bin/env sh
# BRUXEON installer for Linux and macOS.
#
# You never create or activate a virtual environment: pipx installs BRUXEON into
# its own hidden environment and puts the `bruxeon` command on your PATH.
#
#   sh install.sh          # CLI only
#   sh install.sh --gui    # CLI + desktop app
set -eu

EXTRA=""
if [ "${1:-}" = "--gui" ]; then
    EXTRA="[gui]"
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "error: python3 (3.11 or newer) is required." >&2
    exit 1
fi

if command -v pipx >/dev/null 2>&1; then
    PIPX="pipx"
else
    echo "Installing pipx (one-time setup)..."
    python3 -m pip install --user --quiet pipx 2>/dev/null \
        || python3 -m pip install --user --quiet --break-system-packages pipx
    python3 -m pipx ensurepath >/dev/null 2>&1 || true
    PIPX="python3 -m pipx"
fi

echo "Installing BRUXEON${EXTRA:+ with the desktop app}..."
$PIPX install --force ".${EXTRA}"

echo
echo "Done. Open a new terminal and run:  bruxeon --help"
if [ "${EXTRA}" != "" ]; then
    echo "Desktop app:                       bruxeon-gui"
fi
