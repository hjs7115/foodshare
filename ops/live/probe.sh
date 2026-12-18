#!/bin/bash
set -euo pipefail
cd "$HOME/bantting-ops"
name=bantting-failover-$$
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -f "$name.conf"' EXIT
# Use the installed upstream definitions with an unreachable primary in a private proxy.
sed -n '/^upstream foodshare_/,/^}/p' "$HOME/foodshare/nginx/conf.d/default.conf" | sed -E 's/server (backend|frontend):[0-9]+ /server 127.0.0.1:1 /' > "$name.conf"
cat >> "$name.conf" <<'EOF'
log_format probe '$status $upstream_addr $upstream_status';
server {
 listen 8080;
 proxy_set_header Host bantting.store;
 access_log /dev/stdout probe;
 location /api/ {proxy_pass http://foodshare_backend;}
 location / {proxy_pass http://foodshare_frontend;}
}
EOF
docker run -d --name "$name" --network foodshare_foodshare-network -v "$PWD/$name.conf:/etc/nginx/conf.d/default.conf:ro" nginx:1.27-alpine >/dev/null
sleep 5
for path in app api/posts/page?size=1; do
 docker exec "$name" wget -qO /dev/null "http://127.0.0.1:8080/$path"
done
docker logs "$name" 2>&1 | grep '^200 '
test "$(docker logs "$name" 2>&1 | grep -c '^200 .*502, 200')" -eq 2
