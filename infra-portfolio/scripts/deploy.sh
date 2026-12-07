#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p "$ROOT/state" "$ROOT/evidence"
exec 9>"$ROOT/state/deploy.lock"
flock -n 9 || { echo 'DEPLOY_LOCKED'; exit 75; }
REQUESTED=${1:?Usage: deploy.sh image-reference}
# Resolve mutable tags to a local immutable content-addressed image ID.
CANDIDATE=$(docker image inspect --format '{{.Id}}' "$REQUESTED")
PREVIOUS=$(cat "$ROOT/state/current-image" 2>/dev/null || true)
export BACKEND_IMAGE="$CANDIDATE"
DC=(docker compose -f "$ROOT/compose.deploy.yml")
check_health() {
  for i in $(seq 1 "${HEALTH_ATTEMPTS:-60}"); do
    if curl --noproxy '*' --fail --silent --max-time 2 http://127.0.0.1:18081/ | grep -q 'Foodshare API is running'; then
      # A DB-backed read, not just a static liveness response.
      if curl --noproxy '*' --fail --silent --max-time 3 http://127.0.0.1:18081/api/posts > "$ROOT/evidence/posts-response.json"; then return 0; fi
    fi
    sleep "${HEALTH_INTERVAL:-2}"
  done
  return 1
}
echo "$(date -u -Is) DEPLOY_START candidate=$CANDIDATE previous=$PREVIOUS"
if "${DC[@]}" up -d --no-deps backend && check_health; then
  printf '%s\n' "$CANDIDATE" > "$ROOT/state/current-image.tmp"
  mv "$ROOT/state/current-image.tmp" "$ROOT/state/current-image"
  echo "$(date -u -Is) DEPLOY_OK image=$CANDIDATE"
  exit 0
fi
"${DC[@]}" logs --no-color backend > "$ROOT/evidence/failed-deployment.log" 2>&1
echo "$(date -u -Is) DEPLOY_FAILED"
if [[ -z "$PREVIOUS" ]]; then echo 'NO_PREVIOUS_IMAGE_MANUAL_RECOVERY_REQUIRED'; exit 2; fi
export BACKEND_IMAGE="$PREVIOUS"
# Recovery gets its own full startup budget even after a short fault-injection probe.
export HEALTH_ATTEMPTS=90 HEALTH_INTERVAL=2
echo "$(date -u -Is) ROLLBACK_START image=$PREVIOUS"
"${DC[@]}" up -d --no-deps backend
if check_health; then
  echo "$(date -u -Is) ROLLBACK_OK image=$PREVIOUS"
  exit 10 # Deployment failed even though rollback succeeded.
fi
echo "$(date -u -Is) ROLLBACK_FAILED_MANUAL_RECOVERY_REQUIRED"
exit 20
