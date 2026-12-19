#!/usr/bin/env bash
# Keep the local checkout on origin/main and the UX tester's dev server current.
#   sh ui/scripts/ux-sync.sh            sync, then (re)start the tester server if needed
#   sh ui/scripts/ux-sync.sh --stop     stop the tester server this script started
# Ports: UI_PORT (default 5174) and HSC_PORT (default 8771), so the tester never touches Corey's
# own preview on 5173/8770. That preview runs from the same checkout, so Vite hot-reloads the
# pulled client files there too; this script only tells you when it needs a restart.
# Writes runs/ux/{server.pid,server.log,sync.json}. Exit: 0 ok (read "sync" in the output), 5 server
# failed to come up. Never commits, merges, pushes, resets or stashes.
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT" || exit 1
UI_PORT=${UI_PORT:-5174}
HSC_PORT=${HSC_PORT:-8771}
STATE=runs/ux
mkdir -p "$STATE"
PIDF=$STATE/server.pid

port_pids() { lsof -nP -t -iTCP:"$1" -sTCP:LISTEN 2>/dev/null; }

stop_server() {
  if [ -f "$PIDF" ]; then
    pid=$(cat "$PIDF")
    kill "$pid" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    kill -9 "$pid" 2>/dev/null
    rm -f "$PIDF"
  fi
  # The tester's ports are its own: clear anything still listening (orphaned python or vite).
  for p in "$UI_PORT" "$HSC_PORT"; do
    for pid in $(port_pids "$p"); do kill "$pid" 2>/dev/null; done
  done
}

healthy() {
  curl -sf -o /dev/null --max-time 3 "http://127.0.0.1:$HSC_PORT/api/jobs" &&
    curl -sf -o /dev/null --max-time 3 "http://127.0.0.1:$UI_PORT/"
}

start_server() {
  : > "$STATE/server.log"
  UI_PORT=$UI_PORT HSC_PORT=$HSC_PORT nohup node ui/scripts/dev.cjs >> "$STATE/server.log" 2>&1 &
  echo $! > "$PIDF"
  for _ in $(seq 1 90); do healthy && return 0; sleep 1; done
  return 1
}

if [ "${1:-}" = "--stop" ]; then stop_server; echo "stopped"; exit 0; fi

# 1. Sync, fast-forward only. Other writers share this checkout: their uncommitted files are left
# alone (git refuses only if a pulled file overlaps one), and unpushed local commits are theirs to
# push, so a diverged main is reported, never merged or pushed from here.
OLD=$(git rev-parse HEAD)
git fetch -q origin main || echo "WARN fetch failed (network?); staying on $(git rev-parse --short HEAD)"
SYNC=ok
if ! git merge -q --ff-only origin/main 2>"$STATE/merge.err"; then
  if [ "$(git rev-list --count origin/main..HEAD)" -gt 0 ]; then
    SYNC="diverged: $(git rev-list --count origin/main..HEAD) local commits not on origin (another writer will push them)"
  else
    SYNC="blocked: $(head -3 "$STATE/merge.err" | tr '\n' ' ')"
  fi
  echo "WARN sync $SYNC"
fi
NEW=$(git rev-parse HEAD)
CHANGED=$(git diff --name-only "$OLD" "$NEW")

# 2. Dependencies, only when their lockfiles moved.
if [ ! -d ui/node_modules ] || echo "$CHANGED" | grep -q '^ui/package'; then npm ci --prefix ui --silent || exit 1; fi
if echo "$CHANGED" | grep -qE '^(uv\.lock|pyproject\.toml)$'; then uv sync --locked -q || exit 1; fi

# 3. Server. Client-only edits hot-reload; Python, config or build changes need a restart.
NEEDS=$(echo "$CHANGED" | grep -E '^(src/|config/|uv\.lock|pyproject\.toml|ui/vite\.config\.js|ui/package)' | head -1)
RESTARTED=no
# BOM views need generated BOMs (untracked); regenerate when the catalogue or assemblies moved.
if [ ! -f runs/bom/ground-drone/bom.pdf ] || echo "$CHANGED" | grep -qE '^(config/|src/hangar/catalog/|tools/bom\.py)'; then
  uv run --locked python tools/bom.py --all > "$STATE/bom.log" 2>&1 || echo "WARN bom.py failed, see $STATE/bom.log"
fi
# Managed mode: something else (Corey's launchd preview) already serves these ports and we did not
# start it. Reuse it; never stop or restart it. Vite there hot-reloads the pulled files.
if [ ! -f "$PIDF" ] && healthy; then
  NEEDS=""; RESTARTED="no (managed by another process)"
elif [ -n "$NEEDS" ] || ! healthy; then
  stop_server
  start_server || { echo "SERVER FAILED on :$UI_PORT/:$HSC_PORT, last log lines:"; tail -20 "$STATE/server.log"; exit 5; }
  RESTARTED=yes
fi
COREY=no
[ -n "$NEEDS" ] && [ -n "$(port_pids 8770)" ] && COREY=yes

echo "SYNC $SYNC"
echo "HEAD $(git log -1 --format='%h %s' | cut -c1-90)"
if [ "$OLD" != "$NEW" ]; then
  echo "Pulled $(git rev-list --count "$OLD".."$NEW") commits; ui/ changes:"
  git log --format='  %h %s' "$OLD".."$NEW" -- ui | cut -c1-110 | head -20
fi
echo "Tester UI: http://localhost:$UI_PORT/ (restarted: $RESTARTED)"
[ "$COREY" = yes ] && echo "NOTE: server code changed; Corey's preview on :5173/:8770 needs a restart to see it."
SYNC=$(echo "$SYNC" | tr -d '"\\')
printf '{"sync":"%s","head":"%s","previous":"%s","restarted":"%s","ui_url":"http://localhost:%s/","corey_restart_needed":"%s"}\n' \
  "$SYNC" "$NEW" "$OLD" "$RESTARTED" "$UI_PORT" "$COREY" > "$STATE/sync.json"
exit 0
