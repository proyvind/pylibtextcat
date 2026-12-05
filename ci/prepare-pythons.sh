#!/usr/bin/env bash
set -euo pipefail
for version in 3.10 3.11 3.12 3.13 3.14 3.15 3.13t 3.14t 3.15t; do
    tag=cp${version/./}
    abi=${tag%t}-$tag
    python=/opt/python/$abi/bin/python
    if [[ ! -x "$python" ]]; then
        manylinux-interpreters ensure "$abi" || :
    fi
    if [[ ! -x "$python" ]]; then
        uv python install "$version"
        python=$(uv python find --managed-python "$version")
    fi
    "$python" -c 'import sys, sysconfig; v = ".".join(map(str, sys.version_info[:2])); assert v + ("t" if sysconfig.get_config_var("Py_GIL_DISABLED") else "") == sys.argv[1]' "$version"
    echo "$python" >> /opt/pylibtextcat-python-paths
done
