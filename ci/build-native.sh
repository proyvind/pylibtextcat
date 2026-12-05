#!/usr/bin/env bash
set -euo pipefail
prefix=${1:?installation prefix required}
mode=${2:-fixed}
project=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
archive=libexttextcat-3.4.9.tar.xz
curl -fLsS --retry 3 -o "$archive" "https://dev-www.libreoffice.org/src/libexttextcat/$archive"
echo "71e9a3cc6c4a270efd61d76281664341e1fb0412b591f1939516413a992d1e87  $archive" | sha256sum -c -
tar -xf "$archive"
cd libexttextcat-3.4.9
case "$mode" in
    fixed) patch -p1 < "$project/patches/libexttextcat-3.4.9-best-score.patch" ;;
    stock) ;;
    *) exit 2 ;;
esac
./configure --prefix="$prefix" --libdir="$prefix/lib"
make -j2
make install
install -m644 LICENSE "$prefix/share/libexttextcat/UPSTREAM-LICENSE"
install -m644 README "$prefix/share/libexttextcat/UPSTREAM-README"
