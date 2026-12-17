#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
sha256sum --quiet -c SHA256SUMS
python3.12 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --no-index --find-links wheels --requirement requirements.txt
./trace doctor --config examples/enterprise/inventory.json
.venv/bin/python -m lab.enterprise.selfcheck
