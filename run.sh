#!/usr/bin/env bash
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

if [ ! -d "venv" ]; then
    echo "[*] Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

if ! python3 -c "import PyQt6" 2>/dev/null; then
    echo "[*] Installing dependencies..."
    pip3 install -r requirements.txt -q
fi

echo "[*] Launching TorSearch GUI..."
python3 TorSearchGUI.py
