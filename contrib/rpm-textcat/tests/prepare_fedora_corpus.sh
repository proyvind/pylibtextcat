#!/bin/bash
# Download the pinned Fedora 45 corpus. Existing RPMs are reused after verification.
set -euo pipefail
out=${1:?Supply a scratch directory for the RPMs and extracted corpus}
manifest=$(cd "$(dirname "$0")" && pwd)/fedora45.sha256
mkdir -p "$out/packages"
out=$(cd "$out" && pwd)
missing=()
while read -r digest filename; do
    if [[ ! -f "$out/packages/$filename" ]]; then
        missing+=("${filename%.rpm}")
    fi
done < "$manifest"
if (( ${#missing[@]} )); then
    dnf --releasever=45 download --destdir="$out/packages" "${missing[@]}" >&2
fi
(cd "$out/packages" && sha256sum -c "$manifest" >&2)
corpus=$(mktemp -d "$out/extracted.XXXXXXXX")
while read -r digest filename; do
    rpmfile="$out/packages/$filename"
    name=$(rpm -qp --qf '%{NAME}' "$rpmfile")
    mkdir "$corpus/$name"
    rpm2archive -n - < "$rpmfile" | tar -xf - --no-same-owner --no-same-permissions -C "$corpus/$name"
done < "$manifest"
printf '%s\n' "$corpus"
