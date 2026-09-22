#!/usr/bin/env bash
# One local cycle. Intended for cron or launchd. Logs to state/cycle.log.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p state
if [ -d .venv ]; then source .venv/bin/activate; fi
msl-autopilot cycle "$@" >> state/cycle.log 2>&1
