#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
javac --release 21 -d "$out" src/main/java/io/dbnavi/*.java src/test/java/io/dbnavi/*.java
java -cp "$out" io.dbnavi.CoreTest
java -cp "$out" io.dbnavi.WireTest
java -cp "$out" io.dbnavi.CanonicalValuesTest ../spec/extensions/canonical-values/vectors.json
if [[ ${1:-} == --integration ]]; then
  : "${PGJDBC_JAR:?Path to installed PostgreSQL JDBC driver is required}"
  java -cp "$out:$PGJDBC_JAR" io.dbnavi.PostgresIntegration
fi
