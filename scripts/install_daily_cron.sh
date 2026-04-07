#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNNER="$ROOT/scripts/run_daily_generation.sh"
CRON_TMP="$(mktemp)"
TIME_SPEC="${1:-5 8 * * *}"

crontab -l 2>/dev/null | grep -v "run_daily_generation.sh" > "$CRON_TMP" || true
{
  echo "CRON_TZ=Asia/Shanghai"
  echo "$TIME_SPEC $RUNNER"
} >> "$CRON_TMP"

crontab "$CRON_TMP"
rm -f "$CRON_TMP"
echo "Installed cron: $TIME_SPEC $RUNNER"
