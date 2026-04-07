#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/scripts/daily_generation.env"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

mkdir -p "$ROOT/outputs/logs"
cd "$ROOT"
python3 scripts/generate_daily_outputs.py >> "$ROOT/outputs/logs/daily_generation.log" 2>&1
