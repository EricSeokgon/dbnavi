#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
mkdir -p build
javac --release 21 -d "$out" src/main/java/io/dbnavi/*.java
jar --create --file build/dbnavi-wire.jar --main-class io.dbnavi.WireMain -C "$out" .
printf '%s\n' "$PWD/build/dbnavi-wire.jar"
