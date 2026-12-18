#!/usr/bin/env bash
# Make an offline Linux x86-64 kit from a committed checkout and an installed Pi.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
out=${1:-artifacts}
mkdir -p "$out"
out=$(realpath "$out")
rev=$(git rev-parse HEAD)
name=trace-enterprise-${rev:0:12}-linux-x86_64
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
kit="$work/$name"
mkdir -p "$kit/runtime" "$kit/wheels"
git archive "$rev" NORTH-STAR.md requirements.txt pi_harness.py review_packet.py dashboard/{__init__,reviewer,indexer}.py \
    lab/{__init__,engine,skill,output}.py lab/v2/{__init__,index,review,score}.py lab/enterprise \
    pi/extensions/pace.ts examples/enterprise docs/{WORK-COMPUTER,P3-AUDIT,WORKER-POOL,ENTERPRISE-TRANSFER,ENTERPRISE-OPERATIONS,TRANSFER-STUDY,ENTERPRISE-IMPROVEMENTS,V2-GOAL,V2-PLAN}.md \
    packaging/enterprise | tar -xf - -C "$kit"
mv "$kit/packaging/enterprise/"{install.sh,setup.sh,trace} "$kit/"
sed -E 's@\(([A-Z-]+\.md)\)@(docs/\1)@g' "$kit/docs/WORK-COMPUTER.md" > "$kit/SETUP.md"
printf '%s\n' "$rev" > "$kit/REVISION"
pi=${PI_DIR:-$HOME/.local/lib/node_modules/@earendil-works/pi-coding-agent}
test "$(node -p 'require(process.argv[1]).version' "$pi/package.json")" = '1.10.0'
mkdir "$kit/runtime/pi"
cp -a "$pi/"{dist,node_modules,package.json,README.md} "$kit/runtime/pi/"
curl -fsSL --max-time 30 https://raw.githubusercontent.com/earendil-works/pi/v1.10.0/LICENSE -o "$kit/runtime/pi/LICENSE"
cp "${FD_BIN:-$HOME/.local/bin/fd}" "$kit/runtime/fd"
cp "${FD_COPYRIGHT:-/usr/share/doc/fd-find/copyright}" "$kit/runtime/FD-COPYRIGHT"
.venv/bin/python -m pip download --disable-pip-version-check --only-binary=:all: --no-deps -d "$kit/wheels" -r "$kit/requirements.txt"
(cd "$kit" && find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$work" -cf - "$name" | gzip -1 > "$out/$name.tar.gz"
(cd "$out" && sha256sum "$name.tar.gz" | tee "$name.tar.gz.sha256")
