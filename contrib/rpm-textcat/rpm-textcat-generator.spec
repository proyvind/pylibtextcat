Name:           rpm-textcat-generator
Version:        0.1
Release:        1%{?dist}
Summary:        Opt-in file fingerprinting for RPM dependency generators
License:        BSD-3-Clause
URL:            https://github.com/proyvind/pylibtextcat
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  make
BuildRequires:  python3dist(pylibtextcat3) >= 1
Requires:       python3dist(pylibtextcat3) >= 1
Requires:       rpm-build >= 4.20
Requires:       perl-generators

%description
Recognise text file types from byte n-grams and run a single-file dependency
extractor for matching files. The included RPM file attribute lets a spec
select directories containing Perl hooks with generic text magic.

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
%doc contrib/rpm-textcat/README.md
%{_rpmconfigdir}/rpm-textcat
%{_rpmconfigdir}/fileattrs/textcat_perl.attr
%{_rpmconfigdir}/textcat-profiles/

%changelog
* Sat Dec 05 2026 pylibtextcat contributors - 0.1-1
- Package the optional content-based RPM dependency helper.
