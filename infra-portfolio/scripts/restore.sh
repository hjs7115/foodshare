#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
FILE=$(realpath -- "${1:?Usage: restore.sh backup.sql}")
cd -- "$(dirname -- "$FILE")"
sha256sum -c "$(basename -- "$FILE").sha256"
echo "$(date -u -Is) RESTORE_START target=restore-db"
# Hard-coded isolated target; production endpoints are not accepted.
docker compose -f "$ROOT/compose.yml" exec -T restore-db mysql --defaults-extra-file=/tmp/restore.cnf < "$FILE"
docker compose -f "$ROOT/compose.yml" exec -T restore-db mysql --defaults-extra-file=/tmp/restore.cnf -N -e 'SELECT COUNT(*) FROM foodshare_lab.users; SELECT COUNT(*) FROM foodshare_lab.posts;'
echo "$(date -u -Is) RESTORE_OK"
