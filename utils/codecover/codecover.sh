#!/usr/bin/env bash
set -euo pipefail
CODECOVER_PLUGINS="${CODECOVER_PLUGINS:-"'"$CODECOVER_HOME/plugins"'"}"
CODECOVER_CP="$(printf "%s" "$CODECOVER_PLUGINS"/*.jar | tr ' ' ':')"

# Try several possible main classes used across CodeCover builds
for MAIN in org.codecover.batch.Main org.codecover.Main org.codecover.cli.Main; do
  if java -cp "$CODECOVER_CP" "$MAIN" --help >/dev/null 2>&1; then
    exec java -cp "$CODECOVER_CP" "$MAIN" "$@"
  fi
done

echo "[codecover.sh] Could not find a runnable CodeCover CLI main."
echo "You can still run the JUnit runner directly: org.codecover.junit4.core.TestRunner"
exit 1
