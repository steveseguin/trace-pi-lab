#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
case "$#" in
    0) ;;
    1) [ "$1" = "--manual" ] || { echo "Usage: ./install.sh [--manual]" >&2; exit 2; } ;;
    *) echo "Usage: ./install.sh [--manual]" >&2; exit 2 ;;
esac
sha256sum --quiet -c SHA256SUMS
python3.12 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --no-index --find-links wheels --requirement requirements.txt
if [ "${1:-}" = "--manual" ]; then
    scratch=$(mktemp -d)
    trap 'rm -rf "$scratch"' EXIT
    ./trace --db "$scratch/test.sqlite" onsite --config examples/enterprise/inventory.json --folder "$scratch/preview" --count 1
    test -s "$scratch/preview/00001.txt"
else
    ./trace doctor --config examples/enterprise/inventory.json
    .venv/bin/python -m lab.enterprise.selfcheck
fi
