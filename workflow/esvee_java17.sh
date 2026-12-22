#!/usr/bin/env bash
# Mounted over the ESVEE image's java executable; JAR/CLI/version reporting stay native.
set -euo pipefail
exec /opt/wigits-jdk17/bin/java "$@"
