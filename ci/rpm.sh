#!/usr/bin/env bash
set -euo pipefail
version=${1:?package version}
dnf -y install rpm-build gcc python3-devel python3-setuptools python3-wheel pyproject-rpm-macros libexttextcat-devel
top=$(rpmbuild --eval '%{_topdir}')
mkdir -p "$top"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
cp "/sdist/pylibtextcat3-$version.tar.gz" "$top/SOURCES/"
rpmbuild -ba /project/packaging/pylibtextcat3.spec
cp "$top"/RPMS/*/*.rpm "$top"/SRPMS/*.rpm /rpms/
