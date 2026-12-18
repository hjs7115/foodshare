#!/bin/bash
set -euo pipefail
exec 8>"$HOME/bantting-ops/release.lock"
flock -w 1200 8
cd "$HOME/bantting-db"
exec 9>.lock
flock -w 90 9
cd "$(ls -d 20*T*Z-* | sort | tail -1)"
sha256sum -c SHA256SUMS
name=bantting-restore-$$
trap 'docker rm -fv "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --network none --memory 420m --name "$name" -e MYSQL_ALLOW_EMPTY_PASSWORD=yes -e MYSQL_DATABASE=restore_test mysql:8.4 --performance-schema=OFF --innodb-buffer-pool-size=32M >/dev/null
for n in {1..90}; do
 if docker exec "$name" mysql -uroot -Nse 'SELECT 1' restore_test >/dev/null 2>&1 && docker exec "$name" sh -c 'test "$(cat /proc/1/comm)" = mysqld'; then break; fi
 sleep 2
done
gzip -dc db.sql.gz | docker exec -i "$name" mysql -uroot restore_test
checks=$(docker exec "$name" mysql -uroot -Nse 'SHOW TABLES' restore_test | sed 's/.*/CHECK TABLE `&`;/' | docker exec -i "$name" mysql -uroot -NB restore_test)
if echo "$checks" | grep -v $'\tstatus\tOK$'; then exit 1; fi
tables=$(docker exec "$name" mysql -uroot -Nse 'SHOW TABLES' restore_test | wc -l)
expected=$(gzip -dc db.sql.gz | grep -c '^CREATE TABLE')
test "$tables" -eq "$expected"
test "$tables" -gt 0
docker exec "$name" mysql -uroot -Nse 'SELECT COUNT(*) FROM users; SELECT COUNT(*) FROM posts; SELECT COUNT(*) FROM trade_requests' restore_test
echo "restore verified: $tables tables"
