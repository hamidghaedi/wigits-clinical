#!/usr/bin/env bash
# Runtime override only: execute the unchanged image JAR with the mounted JDK17.
set -euo pipefail
java=/opt/wigits-jdk17/bin/java
jar=/usr/local/share/hmftools-esvee-2.0.1-0/esvee.jar
vm=()
app=()
for arg in "$@"; do
  case "$arg" in
    -Xmx*|-Xms*|-XX:*) vm+=("$arg") ;;
    *) app+=("$arg") ;;
  esac
done
export LC_ALL=C
if [[ "${app[0]:-}" == com.hartwig.* ]]; then
  exec "$java" "${vm[@]}" -cp "$jar" "${app[@]}"
fi
exec "$java" "${vm[@]}" -jar "$jar" "${app[@]}"
