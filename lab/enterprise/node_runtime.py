"""Node selection shared by the installer, doctor and native Pi worker.

Keep this file usable with just Python 3.12, before the venv exists.
"""

import os
import re
import subprocess
import sys
from functools import lru_cache


def compatible(version):
    match = re.match(r"v(\d+)\.(\d+)\.", version or "")
    return bool(match and tuple(map(int, match.groups())) >= (22, 19))


def find_node(search_path):
    """Return the first compatible Node, or the first one found for diagnostics."""
    first = (None, None)
    for directory in dict.fromkeys(search_path.split(os.pathsep)):
        if not os.path.isabs(directory):
            continue
        node = os.path.join(directory, "node")
        if not os.path.isfile(node) or not os.access(node, os.X_OK):
            continue
        try:
            version = subprocess.check_output(
                [node, "--version"], stderr=subprocess.DEVNULL, text=True, timeout=3
            ).strip()
        except (OSError, subprocess.SubprocessError, UnicodeError):
            version = None
        if compatible(version):
            return node, version
        if first[0] is None:
            first = node, version
    return first


@lru_cache(maxsize=1)
def mac_node(search_path):
    # Avoid spawning a version probe for every assignment in a campaign.
    node, version = find_node(search_path)
    if not compatible(version):
        found = f" Found {version} at {node}." if version else ""
        raise ValueError(
            f"Pi needs Node 22.19+ on PATH.{found} Install a supported Node or use --manual."
        )
    return node


if __name__ == "__main__":
    try:
        print(mac_node(os.environ["PATH"]))
    except ValueError as error:
        sys.exit(str(error))
