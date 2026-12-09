#!/bin/sh
# Fetch fixed public test vectors once. Work in a fresh directory until extraction succeeds.
set -eu
cd "$(dirname "$0")/.."
base=https://github.com/adamsir32/System-test/releases/download/q43-real-fixture-v1
mkdir -p build
[ ! -e build/q43 ] || { echo 'build/q43 already exists' >&2; exit 1; }
stage=$(mktemp -d build/q43-fetch-XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
curl -fLsS --retry 3 "$base/q43-parts.txt" -o "$stage/parts"
mkdir "$stage/data"
(
  cd "$stage"
  while IFS= read -r part; do
    case "$part" in q43-data-[0-9][0-9][0-9].gz) ;; *) exit 2;; esac
    curl -fLsS --retry 3 "$base/$part" -o chunk.gz
    gzip -dc chunk.gz >> data/data.bin
  done < parts
  curl -fLsS --retry 3 "$base/q43-program.tar.gz" -o program.tar.gz
  tar -xzf program.tar.gz -C data -- tiles.bin objects.bin issue.inc
)
mv "$stage/data" build/q43
