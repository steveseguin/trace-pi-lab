#!/usr/bin/env bash
# Run from a checkout containing the specified Commons Numbers revision or the pinned lab export.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "${1:-private/expand/src/apache--commons-numbers}")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
(cd "$src" && sha256sum --quiet -c "$here/sources.sha256")
cd "$tmp"
mkdir classes
while read -r digest file; do
    mkdir -p "$(dirname "$file")"
    cp -- "$src/$file" "$file"
done < "$here/sources.sha256"
sha256sum --quiet -c "$here/sources.sha256"
find . -name '*.java' -print | sort > files
javac -proc:none -cp classes -d classes @files "$here/NumbersChecks.java"
java -cp classes org.apache.commons.numbers.arrays.NumbersChecks
java -Dorg.apache.commons.numbers.core.DD.fma=false -cp classes org.apache.commons.numbers.arrays.NumbersChecks > no-fma.log
diff -u "$here/observed.txt" no-fma.log
