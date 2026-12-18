#!/bin/sh
# Install the checkout or the offline kit. Neither sends source to a model.
set -eu
umask 077
cd "$(dirname "$0")"

fail() { printf '%s\n' "$*" >&2; exit 1; }
help() {
    cat <<'EOF'
Usage: ./install.sh [--manual] [--check]
  --manual   Skip Pi and Node. Index, inspect and export prompts offline.
  --check    Check prerequisites only. No installation or downloads.

A clone uses pip and, if Pi is missing, npm. The offline kit uses bundled files.
No Codex or model account is required. See docs/INSTALL.md.
EOF
}
manual=no
check=no
for option in "$@"; do
    case "$option" in
        --manual) manual=yes ;;
        --check) check=yes ;;
        --help|-h) help; exit 0 ;;
        *) help >&2; exit 2 ;;
    esac
done

# Only a source checkout contains this layout. Never fall back to online
# installation for an incomplete or damaged distribution.
source_install=no
if [ -L install.sh ] && [ -f packaging/enterprise/install.sh ]; then
    source_install=yes
    echo 'Trace · source install (pip, plus npm if Pi is missing)'
else
    echo 'Trace · offline kit'
    [ -f SHA256SUMS ] && [ -d wheels ] && [ -f REVISION ] ||
        fail 'Incomplete kit. Extract a fresh archive or run ./install.sh from the clone root.'
    sha256sum --quiet -c SHA256SUMS ||
        fail 'Kit checksum mismatch. Extract a fresh copy from the verified archive.'
    printf 'Revision %s\n' "$(cat REVISION)"
fi
echo '1/3  Checking this computer'
[ "$(uname -sm)" = 'Linux x86_64' ] ||
    fail 'The enterprise installer targets Linux x86-64.'
command -v git >/dev/null || fail 'Install Git to read local snapshots.'
python3.12 -c 'import ensurepip, venv' 2>/dev/null ||
    fail 'Install Python 3.12 and its venv module (python3.12-venv on Ubuntu).'

bootstrap=no
if [ "$manual" = no ]; then
    command -v bwrap >/dev/null ||
        fail 'Install Bubblewrap for isolated Pi, or use --manual.'
    /usr/bin/node -e 'const [m,n]=process.versions.node.split(".").map(Number); process.exit(m>22 || m===22 && n>=19 ? 0 : 1)' 2>/dev/null ||
        fail 'Pi needs Node 22.19+ at /usr/bin/node. Use --manual without Node.'
    pi_version() {
        [ -f "$1/dist/bundle/cli.js" ] &&
            [ "$(/usr/bin/node -p 'require(process.argv[1]).version' "$1/package.json" 2>/dev/null)" = '1.10.0' ]
    }
    if [ -d runtime ]; then
        pi_version "$PWD/runtime/pi" && [ -x runtime/fd ] ||
            fail 'Expected Pi 1.10.0 and fd under runtime/. Use a fresh checkout or kit.'
        echo '     Pi 1.10.0 and fd in runtime/'
    elif [ "$source_install" = no ]; then
        fail 'Missing bundled runtime. Extract the verified archive again.'
    elif pi_version "$HOME/.local/lib/node_modules/@earendil-works/pi-coding-agent" && [ -x "$HOME/.local/bin/fd" ]; then
        echo '     Pi 1.10.0 and fd in ~/.local'
    else
        command -v npm >/dev/null ||
            fail 'Install npm to obtain Pi, or use the offline kit or --manual.'
        fd_bin=$(command -v fd || command -v fdfind || true)
        [ -x "$fd_bin" ] || fail 'Install fd (fd-find on Ubuntu), or use --manual.'
        bootstrap=yes
        echo '     Will install Pi 1.10.0 locally in runtime/ and copy fd.'
    fi
fi
if [ "$check" = yes ]; then
    echo 'Prerequisites found. Installation will test the local runtime.'
    exit 0
fi

echo '2/3  Installing dependencies'
python3.12 -m venv .venv
set -- --disable-pip-version-check --only-binary=:all: --quiet -r requirements.txt
if [ "$source_install" = no ]; then
    set -- --no-index --find-links wheels "$@"
fi
.venv/bin/python -m pip install "$@" ||
    fail 'Python installation failed. Check the approved wheel source and Python version.'
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
if [ "$bootstrap" = yes ]; then
    npm install --global --prefix "$scratch/node" --ignore-scripts --no-fund --no-audit \
        @earendil-works/pi-coding-agent@1.10.0
    mkdir "$scratch/runtime"
    mv "$scratch/node/lib/node_modules/@earendil-works/pi-coding-agent" "$scratch/runtime/pi"
    cp "$fd_bin" "$scratch/runtime/fd"
    mv "$scratch/runtime" runtime
fi
echo '3/3  Checking a synthetic example (no real model calls)'
if [ "$manual" = yes ]; then
    ./trace --db "$scratch/test.sqlite" onsite --config examples/enterprise/inventory.json --folder "$scratch/preview" --count 1
    test -s "$scratch/preview/00001.txt"
    echo 'Ready for indexing and manual review. Pi was skipped.'
else
    .venv/bin/python -m lab.enterprise.selfcheck ||
        fail 'Pi loopback test failed. Check Bubblewrap user namespace support and local networking, or use --manual.'
    echo 'Pi passed the loopback test. This does not test your model endpoint.'
fi
echo 'Next, use ./trace prepare or follow docs/INSTALL.md to open a demo.'
