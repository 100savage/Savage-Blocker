#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Savage Blocker 2.1 - Launcher
# Verifies prerequisites and hands off to the Python GUI/CLI.
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/blocker_gui.py"
STATE_DIR="/var/lib/savage-blocker"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'

err()  { echo -e "${RED}[!]${NC} $*" >&2; }
ok()   { echo -e "${GREEN}[*]${NC} $*"; }
warn() { echo -e "${YELLOW}[!]${NC} $*"; }

if [[ $EUID -ne 0 ]]; then
    # sudo preserves XAUTHORITY so a root Tk window can use the user's X11
    # session. Use it when it works non-interactively (e.g. NOPASSWD sudoers
    # or a configured askpass helper); otherwise use pkexec's graphical prompt
    # and pass the Xauthority path explicitly, since pkexec strips it.
    if command -v sudo &>/dev/null && sudo -n true &>/dev/null; then
        exec sudo -n "$SCRIPT_DIR/blocker.sh" "$@"
    elif command -v pkexec &>/dev/null; then
        if [[ -n ${XAUTHORITY:-} && -f $XAUTHORITY ]]; then
            exec pkexec "$SCRIPT_DIR/blocker.sh" --xauthority "$XAUTHORITY" "$@"
        fi
        exec pkexec "$SCRIPT_DIR/blocker.sh" "$@"
    elif command -v sudo &>/dev/null; then
        exec sudo "$SCRIPT_DIR/blocker.sh" "$@"
    else
        err "Root privileges are required to modify /etc/hosts. Install pkexec or sudo."
        exit 1
    fi
fi

# pkexec drops XAUTHORITY; root can read the invoking user's file directly.
if [[ ${1:-} == "--xauthority" ]]; then
    if [[ -f ${2:-} ]]; then
        export XAUTHORITY="$2"
    fi
    shift 2
fi

if [[ ! -f /etc/debian_version ]]; then
    warn "This tool is designed for Debian-based Linux systems."
fi

if ! command -v python3 &>/dev/null; then
    err "python3 is required. Install it with: apt-get install python3"
    exit 1
fi

if ! python3 -I -c "import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)"; then
    err "Python 3.6 or later is required."
    exit 1
fi

if ! python3 -I -c "import tkinter" &>/dev/null; then
    err "python3-tk is required for the GUI. Install it with: apt-get install python3-tk"
    exit 1
fi

mkdir -p "$STATE_DIR"
ok "Launching Savage Blocker..."
exec python3 -I "$PYTHON_SCRIPT" "$@"
