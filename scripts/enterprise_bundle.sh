#!/usr/bin/env bash
# Make a native offline kit from a committed checkout and an installed Pi.
set -euo pipefail
umask 077
unset PYTHONHOME PYTHONPATH
cd "$(git rev-parse --show-toplevel)"
platform=$(uname -sm)
case "$platform" in
    'Linux x86_64') target=linux-x86_64 ;;
    'Darwin arm64') target=macos-arm64 ;;
    'Darwin x86_64') target=macos-x86_64 ;;
    *) echo "Unsupported host $platform." >&2; exit 1 ;;
esac
export COPYFILE_DISABLE=1
.venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' ||
    { echo "Run ./install.sh with Python 3.12 before building." >&2; exit 1; }
out=${1:-artifacts}
mkdir -p "$out"
out=$(cd "$out" && pwd -P)
rev=$(git rev-parse HEAD)
name=trace-enterprise-${rev:0:12}-$target
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
kit="$work/$name"
mkdir -p "$kit/runtime" "$kit/wheels"
git archive "$rev" AGENTS.md LICENSE NORTH-STAR.md requirements.txt pi_harness.py review_packet.py dashboard/{__init__,reviewer,indexer}.py \
    lab/{__init__,engine,skill,output}.py lab/v2/{__init__,index,review,score}.py lab/enterprise \
    scripts/{model_cases,model_study,swarm_cases,swarm_models,transfer_cases}.py \
    pi/extensions/pace.ts examples/enterprise docs/{AGENT-WORKFLOW,INSTALL,DASHBOARD,FINDINGS,WORK-COMPUTER,P3-AUDIT,WORKER-POOL,ENTERPRISE-TRANSFER,ENTERPRISE-OPERATIONS,TRANSFER-STUDY,ENTERPRISE-IMPROVEMENTS,V2-GOAL,V2-PLAN}.md \
    results/{model-study,swarm,passes,expand,guide-study,harness-study,ninja-history,inkling-history}/index.html results/nvidia-study/summary.json packaging/enterprise | tar -xf - -C "$kit"
mv "$kit/packaging/enterprise/"{install.sh,setup.sh,trace} "$kit/"
printf '%s\n' "$platform" > "$kit/PLATFORM"
printf '%s\n' "$rev" > "$kit/REVISION"
if [[ -f runtime/pi/dist/bundle/cli.js ]]; then
    pi=${PI_DIR:-$PWD/runtime/pi}
    fd=${FD_BIN:-$PWD/runtime/fd}
else
    pi=${PI_DIR:-$HOME/.local/lib/node_modules/@earendil-works/pi-coding-agent}
    fd=${FD_BIN:-$HOME/.local/bin/fd}
fi
node_bin=node
copy_flags=-a
if [[ $target == macos-* ]]; then
    node_bin=$(.venv/bin/python -I lab/enterprise/node_runtime.py)
    # Request copy-on-write clones when staging the runtime on APFS.
    copy_flags=-ac
fi
test "$("$node_bin" -p 'require(process.argv[1]).version' "$pi/package.json")" = '1.10.0'
mkdir "$kit/runtime/pi"
cp "$copy_flags" "$pi/"{dist,node_modules,package.json,README.md} "$kit/runtime/pi/"
if [[ -n ${PI_LICENSE:-} ]]; then
    cp "$PI_LICENSE" "$kit/runtime/pi/LICENSE"
else
    cp packaging/enterprise/PI-LICENSE "$kit/runtime/pi/LICENSE"
fi
if [[ $target == linux-* ]]; then
    cp "$fd" "$kit/runtime/fd"
    cp "${FD_COPYRIGHT:-/usr/share/doc/fd-find/copyright}" "$kit/runtime/FD-COPYRIGHT"
fi
.venv/bin/python -m pip download --disable-pip-version-check --only-binary=:all: --no-deps -d "$kit/wheels" -r "$kit/requirements.txt"
.venv/bin/python - "$kit" <<'PYTHON'
import hashlib
import re
import subprocess
import sys
from pathlib import Path
root = Path(sys.argv[1])
rev = (root / "REVISION").read_text().strip()
docs = root / "docs"

# Keep operator references offline, including links to specific sections.
# Historical experiments outside the kit link to the matching Git revision.
def link(match):
    name, anchor = match.groups()
    path = (docs / name).resolve().relative_to(root.resolve())
    if (root / path).exists():
        return match.group()
    kind = subprocess.check_output(["git", "cat-file", "-t", f"{rev}:{path}"], text=True).strip()
    return f"](https://github.com/steveseguin/trace-pi-lab/{kind}/{rev}/{path}{anchor})"

for doc in docs.glob("*.md"):
    doc.write_text(re.sub(r"\]\(([^#:)]+)(#[^)]*|)\)", link, doc.read_text()))
guide = (docs / "INSTALL.md").read_text()
(root / "SETUP.md").write_text(re.sub(r"\]\((?=[A-Z-]+\.md[)#])", "](docs/", guide))

with (root / "SHA256SUMS").open("w") as out:
    for f in sorted(root.rglob("*")):
        if f.is_symlink() or not f.is_file() or f == root / "SHA256SUMS":
            continue
        with f.open("rb") as source:
            print(hashlib.file_digest(source, "sha256").hexdigest(), " ./" + str(f.relative_to(root)), file=out)
PYTHON
tar -C "$work" -cf - "$name" | gzip -1 > "$out/$name.tar.gz"
if [[ $target == macos-* ]]; then
    (cd "$out" && shasum -a 256 "$name.tar.gz" | tee "$name.tar.gz.sha256")
else
    (cd "$out" && sha256sum "$name.tar.gz" | tee "$name.tar.gz.sha256")
fi
