#!/usr/bin/env bash
# Hands-off UX testing: run one Codex tester batch, wait for new UI work, repeat.
#   sh ui/scripts/ux-loop.sh                      in a terminal (or tmux) at the repo root
#   CODEX_FLAGS="-s danger-full-access" sh ui/scripts/ux-loop.sh   extra `codex exec` flags
# Each batch is a fresh `codex exec` on agents/ux-test/codex-prompt.md, so context never piles up.
# Between batches it polls origin every 3 min and starts the next batch when ui/, the lab server,
# brief.md or triage.md changed, or after 30 min (an exploratory batch). Stops when brief.md says
# `status: paused` (checked each poll) or on Ctrl-C. Log: runs/ux/loop.log.
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT" || exit 1
mkdir -p runs/ux
LOG=runs/ux/loop.log
# Codex needs the network (git fetch/push), .git writes and to run node and Playwright. By default
# it runs with your ~/.codex/config.toml, the same permissions as your interactive sessions.
FLAGS=${CODEX_FLAGS:-}
WATCH="ui src/hangar/lab agents/ux-test/brief.md agents/ux-test/triage.md"
PROMPT='You are the UX tester. Read agents/ux-test/codex-prompt.md (the part below the line) and do exactly ONE batch: steps 1 to 6, then stop. Do not do step 7 (waiting); the loop script handles it. Batches change only findings files, so skip tools/check.sh and the handoff-review agent.'

paused() { git show origin/main:agents/ux-test/brief.md 2>/dev/null | grep -q '^status: paused'; }

while :; do
  git fetch -q origin main
  if paused; then echo "$(date '+%F %T') paused by brief.md; checking again in 5 min" | tee -a "$LOG"; sleep 300; continue; fi
  echo "$(date '+%F %T') batch start at $(git rev-parse --short origin/main)" | tee -a "$LOG"
  # shellcheck disable=SC2086
  T0=$(date +%s)
  codex exec $FLAGS "$PROMPT" >> "$LOG" 2>&1
  RC=$?
  echo "$(date '+%F %T') batch exit $RC" | tee -a "$LOG"
  if [ "$RC" -ne 0 ] && [ $(( $(date +%s) - T0 )) -lt 60 ]; then
    echo "codex exec failed at once (see $LOG); fix CODEX_FLAGS or the codex install, then rerun." | tee -a "$LOG"
    exit 1
  fi
  BASE=$(git rev-parse origin/main)
  for _ in $(seq 1 10); do
    sleep 180
    git fetch -q origin main
    # shellcheck disable=SC2086
    [ -n "$(git log --format=%h "$BASE"..origin/main -- $WATCH)" ] && break
  done
done
