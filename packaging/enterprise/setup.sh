#!/bin/sh
# First installation and inventory only. Never sends source to a model.
set -eu
umask 077
usage() {
    echo 'Usage: ./setup.sh [--manual] REPOSITORY_PARENT [--repo NAME ...] [--model ID] [--port PORT]' >&2
    exit 2
}
manual=no
if [ "${1:-}" = "--manual" ]; then
    manual=yes
    shift
fi
[ "$#" -gt 0 ] && [ -d "$1" ] || usage
root=$(CDPATH= cd -- "$1" && pwd -P)
shift
cd "$(dirname "$0")"
[ ! -e private/site.json ] || {
    echo 'An inventory already exists. Use ./trace prepare with --config and a new filename.' >&2
    exit 1
}
if [ "$manual" = yes ]; then
    ./install.sh --manual
else
    ./install.sh
fi
./trace prepare "$root" "$@"
echo 'Review the inventory and deployment assumptions in private/site.json.'
echo 'Then run ./trace onsite --mapped --count 10 to prepare prompts without inference.'
echo 'See SETUP.md for running the local model or collecting chat replies.'
