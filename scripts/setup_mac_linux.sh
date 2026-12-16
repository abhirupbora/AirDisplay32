#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$REPO_ROOT/.venv"

echo "=== AirDisplay32 v2.0.0 Setup (macOS / Linux) ==="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required but was not found on PATH."
  exit 1
fi

if [ ! -d "$VENV_DIR" ]; then
  echo "Creating virtual environment at $VENV_DIR..."
  python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

echo "Upgrading pip and installing host dependencies..."
python -m pip install --upgrade pip
python -m pip install -r "$REPO_ROOT/host/requirements.txt"

echo ""
echo "Setup complete! Activate the environment and launch AirDisplay32:"
echo "  source \"$VENV_DIR/bin/activate\""
echo "  python \"$REPO_ROOT/host/airdisplay.py\"       # Instant CLI streamer"
echo "  python \"$REPO_ROOT/host/airdisplay_gui.py\"   # Optional Desktop GUI"
