#!/bin/bash
set -euo pipefail
umask 077
dir="$HOME/bantting-db"
mkdir -p "$dir"
cd "$dir"
exec 9>.lock
flock -w 90 9
test "$(df -Pm . | awk 'END {print $4}')" -gt 1024
name=$(date -u +%Y%m%dT%H%M%SZ)-$$
mkdir ".$name"
trap 'rm -f ".$name/db.sql.gz" ".$name/SHA256SUMS"; rmdir ".$name" 2>/dev/null || true' EXIT
docker exec foodshare-mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" exec mysqldump -u"$MYSQL_USER" --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF --hex-blob --default-character-set=utf8mb4 "$MYSQL_DATABASE"' | gzip > ".$name/db.sql.gz"
gzip -t ".$name/db.sql.gz"
(cd ".$name" && sha256sum db.sql.gz > SHA256SUMS && sha256sum -c SHA256SUMS)
mv ".$name" "$name"
echo "backup $name"
for old in $(find . -mindepth 1 -maxdepth 1 -type d -name '20*T*Z-*' -mtime +13); do
  rm -f "$old/db.sql.gz" "$old/SHA256SUMS"
  rmdir "$old"
done
