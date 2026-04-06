#!/usr/bin/env bash
set -euo pipefail

# CORE Vy-agent (chosen stack).
# EXTRA options (UI-TARS-desktop, Langfuse, CrewAI, Mem0, etc.) can be added later.

echo "[1/4] Installing Python dependencies..."
python3 -m pip install -r requirements.txt

echo "[2/4] Installing PyInstaller..."
python3 -m pip install pyinstaller

echo "[3/4] Building VyAgent binary with PyInstaller..."
pyinstaller --noconfirm --clean --onefile --windowed --name VyAgent \
  --add-data "config:config" \
  --add-data "src:src" \
  --add-data "logs:logs" \
  run_vy.py

echo "[4/4] Ensuring runtime files in dist..."
mkdir -p dist/config dist/logs
if [ -f config/config.yaml ]; then cp -f config/config.yaml dist/config/config.yaml; fi
if [ -f logs/task_log.log ]; then cp -f logs/task_log.log dist/logs/task_log.log; fi
if [ -f logs/undo_log.json ]; then cp -f logs/undo_log.json dist/logs/undo_log.json; fi
if [ -f logs/agent_memory.json ]; then cp -f logs/agent_memory.json dist/logs/agent_memory.json; fi

echo "Build complete: dist/VyAgent"
