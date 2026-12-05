%global base_version 1.0.0
%global prerelease rc1
%global pypi_version %{base_version}%{?prerelease}
Name:           python-pylibtextcat
Version:        %{base_version}%{?prerelease:~%{prerelease}}
Release:        1%{?dist}
Summary:        Python bindings for libexttextcat language identification
License:        BSD-3-Clause
URL:            https://github.com/proyvind/pylibtextcat
Source0:        https://files.pythonhosted.org/packages/source/p/pylibtextcat/pylibtextcat-%{pypi_version}.tar.gz
BuildRequires:  gcc
BuildRequires:  python3-devel
BuildRequires:  python3-setuptools >= 77
BuildRequires:  python3-wheel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  pkgconfig(libexttextcat) >= 3.4.9

%description
Python bindings for classifying text and training language profiles with
the system libexttextcat library.

%package -n python3-pylibtextcat
Summary:        %{summary}
Requires:       libexttextcat >= 3.4.9

%description -n python3-pylibtextcat
Detect the language of text, rank candidate profiles and train custom
profiles from Python 3.

%prep
%autosetup -n pylibtextcat-%{pypi_version}

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -l textcat _textcat

%check
src="$PWD"
cd %{_tmppath}
export TEXTCAT_DATA="$(pkg-config --variable=pkgdatadir libexttextcat)"
PYTHONPATH="%{buildroot}%{python3_sitearch}" %{python3} -m unittest discover -s "$src/tests" -v

%files -n python3-pylibtextcat -f %{pyproject_files}
%doc README NEWS
