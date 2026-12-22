#!/bin/sh
# Install the checkout or the offline kit. Neither sends source to a model.
set -eu
umask 077
# pip can count packages on PYTHONPATH as installed even in an isolated venv.
unset PYTHONHOME PYTHONPATH
CDPATH= cd "$(dirname "$0")"

fail() { printf '%s\n' "$*" >&2; exit 1; }
help() {
    cat <<'EOF'
Usage: ./install.sh [--manual] [--check]
  --manual   Skip Pi and Node. Use manual review or a direct local model.
  --check    Check prerequisites only. No installation or downloads.

Supports Linux x86-64 and macOS on Apple silicon or Intel.
A clone uses pip and, if Pi is missing, npm. Use an offline kit for your platform.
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

platform=$(uname -sm)
case "$platform" in
    'Linux x86_64') mac=no ;;
    'Darwin arm64'|'Darwin x86_64') mac=yes ;;
    *) fail "Unsupported platform $platform. Use Linux x86-64 or macOS on Apple silicon or Intel." ;;
esac

# Only a source checkout contains this layout. Never fall back to online
# installation for an incomplete or damaged distribution.
source_install=no
if [ -L install.sh ] && [ -f packaging/enterprise/install.sh ]; then
    source_install=yes
    echo "Trace · source install · $platform"
else
    echo "Trace · offline kit · $platform"
    [ -f SHA256SUMS ] && [ -d wheels ] && [ -f REVISION ] ||
        fail 'Incomplete kit. Extract a fresh archive or run ./install.sh from the clone root.'
    if [ "$mac" = yes ]; then
        shasum -a 256 -c SHA256SUMS >/dev/null
    else
        sha256sum --quiet -c SHA256SUMS
    fi || fail 'Kit checksum mismatch. Extract a fresh copy from the verified archive.'
    # Kits predating PLATFORM were only built for Linux x86-64.
    target='Linux x86_64'
    if [ -f PLATFORM ]; then target=$(cat PLATFORM); fi
    [ "$target" = "$platform" ] ||
        fail "This kit targets $target. Use a kit built for $platform or install from a clone."
    printf 'Revision %s\n' "$(cat REVISION)"
fi
echo '1/3  Checking this computer'
git --version >/dev/null 2>&1 || fail 'Install Git to read local snapshots.'
python3.12 -c 'import ensurepip, venv' 2>/dev/null ||
    fail 'Install Python 3.12 with venv and put python3.12 on PATH (python3.12-venv on Ubuntu).'
if [ "$source_install" = no ]; then
    # A native Mac terminal can still find an Intel Python first on PATH.
    python3.12 -c 'import platform, sys; sys.exit(platform.machine() != sys.argv[1])' "${platform#* }" ||
        fail "This kit needs a native ${platform#* } Python 3.12. Check python3.12 on PATH."
fi

bootstrap=no
if [ "$manual" = no ]; then
    if [ "$mac" = yes ]; then
        # A shell version manager can hide a newer Homebrew Node on PATH.
        node_bin=$(python3.12 -I lab/enterprise/node_runtime.py)
        echo "     Using $node_bin for Pi."
        runtime='Pi 1.10.0'
        echo '     On macOS Pi runs as your user with model tools disabled and no filesystem sandbox.'
    else
        command -v bwrap >/dev/null ||
            fail 'Install Bubblewrap for isolated Pi, or use --manual.'
        node_bin=/usr/bin/node
        runtime='Pi 1.10.0 and fd'
    fi
    if [ "$mac" = no ]; then
        "$node_bin" -e 'const [m,n]=process.versions.node.split(".").map(Number); process.exit(m>22 || m===22 && n>=19 ? 0 : 1)' 2>/dev/null ||
            fail "Pi needs Node 22.19+ at /usr/bin/node. Use --manual without Node."
        # An installed Bubblewrap can still be blocked by the host's namespace policy.
        bwrap --die-with-parent --unshare-pid --new-session --ro-bind /usr /usr \
            --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
            --tmpfs /tmp --dev /dev "$node_bin" --version >/dev/null ||
            fail 'Bubblewrap could not start Node. Check user namespace support with your administrator, or use --manual.'
    fi
    pi_version() {
        [ -f "$1/dist/bundle/cli.js" ] &&
            [ "$("$node_bin" -p 'require(process.argv[1]).version' "$1/package.json" 2>/dev/null)" = '1.10.0' ]
    }
    if [ -e runtime ]; then
        pi_version "$PWD/runtime/pi" && { [ "$mac" = yes ] || [ -x runtime/fd ]; } ||
            fail "Expected $runtime under runtime/. Use a fresh checkout or kit."
        echo "     $runtime in runtime/"
    elif [ "$source_install" = no ]; then
        fail 'Missing bundled runtime. Extract the verified archive again.'
    elif [ "$mac" = no ] && pi_version "$HOME/.local/lib/node_modules/@earendil-works/pi-coding-agent" && [ -x "$HOME/.local/bin/fd" ]; then
        echo '     Pi 1.10.0 and fd in ~/.local'
    else
        command -v npm >/dev/null ||
            fail 'Install npm to obtain Pi, or use the offline kit or --manual.'
        if [ "$mac" = no ]; then
            fd_bin=$(command -v fd || command -v fdfind || true)
            [ -x "$fd_bin" ] || fail 'Install fd (fd-find on Ubuntu), or use --manual.'
        fi
        bootstrap=yes
        echo "     Will install $runtime locally in runtime/."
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
    # --no-index alone still follows remote find-links in pip settings.
    export PIP_CONFIG_FILE=/dev/null
    set -- --isolated install --no-index --find-links wheels "$@"
else
    set -- install "$@"
fi
.venv/bin/python -m pip "$@" ||
    fail 'Python installation failed. Check the approved wheel source and Python version.'
.venv/bin/python -I -c 'import flask' ||
    fail 'The dashboard dependencies could not load. Check the Python installation and rerun ./install.sh.'
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
if [ "$bootstrap" = yes ]; then
    # Keep npm writes private, including on machines with an unwritable ~/.npm.
    # npm's env shebang must use the same Node as the worker.
    PATH="${node_bin%/*}:$PATH" npm_config_cache="$scratch/npm-cache" \
        npm install --global --prefix "$scratch/node" --ignore-scripts --no-fund --no-audit \
        @earendil-works/pi-coding-agent@1.10.0 ||
        fail 'Pi installation failed. Check free disk space, npm and registry access, or use the offline kit or --manual.'
    package="$scratch/node/lib/node_modules/@earendil-works/pi-coding-agent"
    pi_version "$package" || fail 'npm did not install the expected Pi 1.10.0 package.'
    mkdir "$scratch/runtime"
    mv "$package" "$scratch/runtime/pi"
    if [ "$mac" = no ]; then cp "$fd_bin" "$scratch/runtime/fd"; fi
    mv "$scratch/runtime" runtime
fi
echo '3/3  Checking a synthetic example (no real model calls)'
if [ "$manual" = yes ]; then
    ./trace --db "$scratch/test.sqlite" onsite --config examples/enterprise/inventory.json --folder "$scratch/preview" --count 1
    test -s "$scratch/preview/00001.txt"
    echo 'Ready for indexing, manual review and direct local models. Pi was skipped.'
else
    if ! PYTHONPATH="$PWD" PYTHONSAFEPATH=1 .venv/bin/python -m lab.enterprise.selfcheck; then
        if [ "$mac" = yes ]; then
            fail 'Pi loopback test failed. Check Node on PATH and local networking, or use --manual.'
        fi
        fail 'Pi loopback test failed. Check Bubblewrap user namespace support and local networking, or use --manual.'
    fi
    echo 'Pi passed the loopback test. This does not test your model endpoint.'
fi
echo 'Next, use ./trace prepare or follow docs/INSTALL.md to open a demo.'
