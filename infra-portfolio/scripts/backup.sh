#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
OUT=${BACKUP_DIR:-$ROOT/backups}
mkdir -p "$OUT"
exec 9>"$OUT/.backup.lock"
flock -n 9 || { echo 'ERROR: backup already running' >&2; exit 75; }
STAMP=$(date -u +%Y%m%dT%H%M%S%N)
NAME="foodshare_lab_${STAMP}.sql"
TEMP="$OUT/$NAME.partial"
trap 'rm -f -- "$TEMP"' EXIT
echo "$(date -u -Is) BACKUP_START"
docker compose -f "$ROOT/compose.yml" exec -T source-db mysqldump \
  --defaults-extra-file="${BACKUP_CONFIG:-/tmp/backup.cnf}" \
  --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF \
  --databases foodshare_lab > "$TEMP"
test -s "$TEMP"
mv -- "$TEMP" "$OUT/$NAME"
(cd "$OUT" && sha256sum "$NAME" > "$NAME.sha256")
echo "$(date -u -Is) BACKUP_OK $NAME bytes=$(stat -c %s "$OUT/$NAME")"
# Retention only after a successful backup; only this lab's file prefix.
find "$OUT" -maxdepth 1 -type f -name 'foodshare_lab_*.sql*' -mtime +7 -print -delete
