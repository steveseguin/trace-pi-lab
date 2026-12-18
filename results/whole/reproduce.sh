#!/usr/bin/env bash
# Usage: bash reproduce.sh /path/to/commons-exec /path/to/maven-clean-plugin
# Read only the pinned source blobs. Fetch only pinned libraries from Maven Central.
set -euo pipefail
study=$(cd "$(dirname "$0")" && pwd)
exec_repo=$(realpath "${1:?provide a commons-exec git checkout}")
clean_repo=$(realpath "${2:?provide a maven-clean-plugin git checkout}")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir src classes lib
export LC_ALL=C.UTF-8
for f in LogOutputStream StreamPumper util/DebugUtils; do
    git -C "$exec_repo" show "87c5a1900454c7dbb6774041d0c12f9cf52da9ae:src/main/java/org/apache/commons/exec/$f.java" > "src/${f##*/}.java"
done
javac -proc:none -d classes src/*.java "$study/StreamChecks.java"
java -cp classes StreamChecks | tee stream.txt
diff -u "$study/stream-checks.txt" stream.txt
for path in org/apache/maven/{maven-core,maven-plugin-api,maven-model,maven-settings,maven-artifact}/3.9.16 \
    org/apache/maven/resolver/maven-resolver-api/1.9.27 org/codehaus/plexus/plexus-utils/3.6.2 \
    org/apache/maven/plugin-tools/maven-plugin-annotations/3.15.1; do
    name=$(basename "$(dirname "$path")")-$(basename "$path").jar
    curl -fsS --max-time 60 "https://repo.maven.apache.org/maven2/$path/$name" -o "lib/$name"
done
sha256sum -c "$study/maven-libraries.sha256"
mkdir plugin
for f in CleanMojo Cleaner Fileset GlobSelector Selector; do
    git -C "$clean_repo" show "bcf9f682eeacff7ae9e2b25cd6514c2a2267c3c1:src/main/java/org/apache/maven/plugins/clean/$f.java" > "plugin/$f.java"
done
javac -proc:none -cp 'lib/*' -d classes plugin/*.java "$study/ListenerChecks.java"
java -cp 'classes:lib/*' org.apache.maven.plugins.clean.ListenerChecks | tee listener.txt
diff -u "$study/listener-checks.txt" listener.txt
