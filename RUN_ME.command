#!/bin/bash
set -e

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required but not found."
  exit 1
fi

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

source ".venv/bin/activate"
python -m pip install --upgrade pip
pip install -r requirements.txt

if [ -z "$ANTHROPIC_API_KEY" ]; then
  echo "Anthropic API key not set in environment."
  read -r -s -p "Enter Anthropic API key (leave blank to use config.yaml): " ANTHROPIC_API_KEY
  echo ""
  if [ -n "$ANTHROPIC_API_KEY" ]; then
    export ANTHROPIC_API_KEY
  fi
fi

python3 -m agent.main
