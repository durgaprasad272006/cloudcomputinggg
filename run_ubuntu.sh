#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Starting Cloud-Based Inventory Management (DURGA PRASAD - 4MH24CA015)..."
echo "Open in browser: http://localhost:${PORT:-5000}"
exec python3 app.py
