#!/usr/bin/env bash
set -euo pipefail
mode=${1:?build or test}
version=${2:?package version}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
case "$mode" in
    build)
        prefix=$work/native
        bash /project/ci/build-native.sh "$prefix"
        export PKG_CONFIG_PATH="$prefix/lib/pkgconfig" LD_LIBRARY_PATH="$prefix/lib"
        export PYLIBTEXTCAT_BUNDLE_DATA="$prefix/share/libexttextcat" CC=gcc LDSHARED='gcc -shared'
        ;;
    test)
        unset LD_LIBRARY_PATH PKG_CONFIG_PATH TEXTCAT_DATA PYTHONPATH
        test ! -e /usr/share/libexttextcat/fpdb.conf
        test ! -e /usr/local/share/libexttextcat/fpdb.conf
        if ldconfig -p | grep -q libexttextcat; then exit 1; fi
        ;;
    *) exit 2 ;;
esac
while IFS= read -r python; do
    task=$(mktemp -d "$work/abi-XXXXXXXX")
    if [[ "$mode" == build ]]; then
        tar -xzf "/sdist/pylibtextcat3-$version.tar.gz" -C "$task"
        uv build --wheel --python "$python" --out-dir "$task/raw" "$task/pylibtextcat3-$version"
        auditwheel repair --plat "manylinux_2_28_$(uname -m)" --wheel-dir /wheels "$task"/raw/*.whl
    else
        uv venv --python "$python" "$task/venv"
        target="$task/venv/bin/python"
        uv pip install --offline --python "$target" --no-index --find-links /wheels "pylibtextcat3==$version"
        "$target" -I /project/ci/smoke.py "$version"
        "$target" -I -c 'import _textcat,sys,sysconfig; assert not sysconfig.get_config_var("Py_GIL_DISABLED") or not sys._is_gil_enabled()'
    fi
done < /opt/pylibtextcat-python-paths
