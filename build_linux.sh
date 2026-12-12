#!/usr/bin/env bash
# Build Listora for Linux (same spec as the Windows build).
# Output: dist/Listora/Listora — share the whole dist/Listora folder.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv-build/bin/python" ]; then
    echo "Creating build environment in .venv-build ..."
    python3 -m venv .venv-build
fi

# shellcheck disable=SC1091
source ".venv-build/bin/activate"

echo "Installing build dependencies ..."
python -m pip install --upgrade pip
# Note: selenium is intentionally NOT installed — the packaged app
# must not contain the legacy automation script.
python -m pip install customtkinter "sqlalchemy>=2.0" pyinstaller

echo "Building Listora with PyInstaller ..."
python -m PyInstaller --noconfirm --clean listora.spec

echo
echo "Build succeeded: $(pwd)/dist/Listora/Listora"
echo "Share the whole dist/Listora folder — the binary needs _internal/."
