Name:           rpm-textcat-generator
Version:        0.2
Release:        1%{?dist}
Summary:        RPM file dependency generator for stylesheets, schemas and GNU ld inputs
License:        BSD-3-Clause
URL:            https://github.com/proyvind/pylibtextcat
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  make
BuildRequires:  python3dist(pylibtextcat3) >= 1
Requires:       python3dist(pylibtextcat3) >= 1
Requires:       rpm-build >= 4.20
Suggests:       perl-generators

%description
Identify local stylesheet, schema and linker inputs under directories selected
by a package spec. Generate per-file requirements for XSLT, RELAX NG XML and
native GNU ld input scripts. A separate attribute can use Fedora's Perl
extractor for extensionless hooks.

%prep
%autosetup

%build
%make_build -C contrib/rpm-textcat

%install
%make_install -C contrib/rpm-textcat

%check
%make_build -C contrib/rpm-textcat check

%files
%license COPYING
%doc contrib/rpm-textcat/README.md contrib/rpm-textcat/VALIDATION.md
%{_rpmconfigdir}/rpm-textcat
%{_rpmconfigdir}/rpm_textcat_resources.py
%{_rpmconfigdir}/fileattrs/textcat_resources.attr
%{_rpmconfigdir}/fileattrs/textcat_perl.attr
%{_rpmconfigdir}/textcat-profiles/

%changelog
* Sat Dec 05 2026 pylibtextcat contributors - 0.2-1
- Extract local dependencies from XSLT, RELAX NG and native GNU ld inputs.

* Sat Dec 05 2026 pylibtextcat contributors - 0.1-1
- Package the optional content-based RPM dependency helper.
