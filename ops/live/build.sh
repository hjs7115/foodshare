#!/bin/bash
set -eu
cd "$HOME/bantting-ops"
mkdir -p cache
# Tests run on GitHub. Only package verified sources here, using the local browser config.
docker run --rm --memory=600m --memory-swap=900m --cpus=1 -v "$PWD/cache:/gradle" -e GRADLE_USER_HOME=/gradle -v "$PWD/tree:/workspace" -w /workspace eclipse-temurin:21-jdk sh gradlew bootJar --no-daemon --max-workers=1 '-Dorg.gradle.jvmargs=-Xmx256m -XX:MaxMetaspaceSize=192m'
docker run --rm --memory=650m --memory-swap=900m --cpus=1 -v "$PWD/tree:/app" -w /app --env-file "$PWD/browser.env" node:22-alpine sh -ec 'npm ci --no-audit --no-fund && npm run build'
