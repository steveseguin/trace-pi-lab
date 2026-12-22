#!/bin/sh
# First installation and inventory only. Never sends source to a model.
set -eu
umask 077
usage() {
    cat <<'EOF'
Usage: ./setup.sh --demo [--port DASHBOARD_PORT]
       ./setup.sh [--manual|--direct] CHECKOUT_OR_PARENT [--all-source] [--contracts] [--repo NAME ...] [--model ID] [--port PORT]
  --demo       Set up two bundled example files and open a local server. No model.
  --direct     Install without Pi, draft the inventory and serve the local dashboard.
  --manual     Install without Pi and draft only. Direct reviews are also available.
  --all-source Include supported tests, scripts and configurations.
  --contracts  Include recovered Java examples in assisted reviews.
  --repo NAME  Limit to a direct child Git checkout. Repeat for more.
  --model ID   Exact approved model identifier on the loopback service.
  --port PORT  Model HTTP port (default 8000). Dashboard uses 8732.

A clone uses pip and may install Pi with npm. A packaged kit installs offline.
Setup drafts an inventory. Inspect it before indexing. No Codex or model calls.
See docs/INSTALL.md for a demo, prerequisites, scope and update instructions.
EOF
}
manual=no
direct=no
case "${1:-}" in
    --manual) manual=yes; shift ;;
    --direct) manual=yes; direct=yes; shift ;;
esac
case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    --demo)
        [ "$direct" = no ] || { usage >&2; exit 2; }
        shift
        if [ "$#" -gt 0 ]; then
            [ "$#" -eq 2 ] && [ "$1" = --port ] || { usage >&2; exit 2; }
        fi
        cd "$(dirname "$0")"
        ./install.sh --manual
        exec ./trace demo "$@"
        ;;
    '') usage >&2; exit 2 ;;
esac
[ -d "$1" ] || { echo 'Expected a Git checkout or a parent directory containing Git checkouts.' >&2; exit 2; }
root=$(CDPATH= cd -- "$1" && pwd -P)
shift
for option in "$@"; do
    # Also catch the unambiguous abbreviations recognized by argparse.
    case "${option%%=*}" in
        --conf|--confi|--config)
            echo 'Use ./trace prepare for custom inventory paths. Setup writes private/site.json.' >&2
            exit 2 ;;
        -h|--help) usage; exit 0 ;;
    esac
done
cd "$(dirname "$0")"
[ -x ./trace ] && [ -f requirements.txt ] || { echo 'Run ./setup.sh from the clone or kit root.' >&2; exit 1; }
[ ! -e private/site.json ] || {
    if [ "$direct" = yes ]; then
        echo 'An inventory already exists. Resume with ./trace serve --direct' >&2
    else
        echo 'An inventory already exists. Open it with ./trace serve --config private/site.json' >&2
    fi
    echo 'For a new snapshot use ./trace prepare with --config and a new filename.' >&2
    exit 1
}
if [ "$manual" = yes ]; then
    ./install.sh --manual
else
    ./install.sh
fi
echo 'Preparing local inventory from committed Git snapshots. No indexing or model inference yet.'
./trace prepare "$root" "$@"
if [ "$direct" = yes ]; then
    echo 'Inspect the draft in Setup & Pi before building. No inference starts automatically.'
    echo 'To resume later, run ./trace serve --direct'
    exec ./trace serve --direct
fi
cat <<'EOF'
Check the generated inventory, especially file lists, active versions and model settings.
For the default inventory run these from the installation directory after approval:
  ./trace serve --config private/site.json
Open http://127.0.0.1:8732/ on this computer. Keep this terminal open.
Choose Setup & Pi, then Build index & queues. Run Audit coverage before inference.
See docs/INSTALL.md for preprocessing, coverage checks and first review.
EOF
