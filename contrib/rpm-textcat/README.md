# File fingerprints for RPM dependency generation

An extensionless script loaded by another program can look like ordinary text to RPM. This optional build helper uses pylibtextcat3 to identify such files by their contents. The included file attribute sends matching Perl source to Fedora’s existing `perl.req` extractor. A `use Digest::SHA` declaration can then become `perl(Digest::SHA)` in the binary RPM, attached to the file that needs it.

This is a standalone add-on for RPM 4.20 or later. Install it on the build machine. Each package opts in by selecting a path in its spec. Its first use case is a directory where an application loads hooks or plugins. The supplied profiles cover Perl, Python, shell and English prose. The shipped attribute generates Perl requirements. Python import names alone do not determine which RPM provides a module.

## Try it

In a Fedora build environment, install `rpm-build`, `perl-generators`, `make` and pylibtextcat3 1.0 or newer for the Python interpreter used by the generator. Run the checks and installation from this directory.

```sh
make check
make install
make check-rpm
```

`make install` writes to RPM’s configuration directory. For staging a distribution package, it honours `DESTDIR` and `RPMCONFIGDIR`. A spec for the add-on is included. These commands build it from the root of this Git checkout once the build requirements are installed.

```sh
src=$(rpm --eval '%{_sourcedir}')
mkdir -p "$src"
git archive --format=tar.gz --prefix=rpm-textcat-generator-0.1/ \
    -o "$src/rpm-textcat-generator-0.1.tar.gz" HEAD
rpmbuild -ba contrib/rpm-textcat/rpm-textcat-generator.spec
```

If the binding is available as a wheel on your build machine, you can use a dedicated virtual environment. A disposable build environment can use the following setup.

```sh
python3 -m venv /opt/rpm-textcat
/opt/rpm-textcat/bin/pip install pylibtextcat3==1.0.0
make PYTHON=/opt/rpm-textcat/bin/python check install
```

For this installation, put `%global _textcat_python /opt/rpm-textcat/bin/python` in the spec that uses the generator. For the integration test, set `RPM_TEXTCAT_PYTHON=/opt/rpm-textcat/bin/python` when running `make check-rpm`.

## Enable it in a package

Set the path to the directory where the application loads its scripts.

```spec
%global _textcat_perl_path ^%{_libexecdir}/myapp/hooks/[^/]+$
BuildRequires: rpm-textcat-generator
```

RPM requires both the selected path and a `text/plain` MIME match. A package that leaves the path undefined keeps its usual generator behaviour. The helper reads at most 8 KiB per regular file. For an accepted Perl match it passes an open file descriptor to `perl.req`, then emits the extractor’s dependency lines with RPM’s original filename. RPM’s dependency filters and per-file accounting still apply. The build machine can use the helper offline.

## Inspect or extend the classifier

```sh
rpmcfg=$(rpm --eval '%{_rpmconfigdir}')
printf '%s\n' /path/to/a/hook | "$rpmcfg/rpm-textcat" identify
```

The output contains a label, a tab and the input path. A question mark means the classifier abstained. It skips symlinks, special files, samples shorter than 96 bytes and samples containing binary control characters. A match also needs a single candidate accepted by libexttextcat, at least 48 distinct n-grams and a mean rank distance of at most 330. These settings were exercised on small held-out fixtures. Evaluate recall and false positives on the directories you intend to enable, especially for unfamiliar formats or files that start with long comment headers.

To train different file types, supply one representative `.txt` corpus per label, including examples of competing file types. The trainer builds byte-based profiles with pylibtextcat3’s native `create_fingerprint`. Keep evaluation files separate from the training material.

```sh
python3 train.py /path/to/corpora /path/to/profiles
printf '%s\n' /path/to/sample | "$rpmcfg/rpm-textcat" --profiles /path/to/profiles identify
```

A second file attribute can use `rpm-textcat --profiles DIR generate LABEL COMMAND [ARG ...]` for `Requires` or `Provides`. Declare its protocol as `multifile`. The downstream command receives one filename on standard input and emits one RPM dependency per line. It runs once per accepted file, preserving attribution. Use `generate --by-fd` for extractors that only need file contents on Linux. Leave that option out for extractors that rely on the original path. The wrapper invokes the configured program directly and retains its output until the batch succeeds.

## What the RPM test checks

`make check-rpm` builds the same package three times. It first leaves the generator disabled, then enables it for one directory, then applies RPM’s own dependency exclusion to that directory. It queries both package-level metadata and `FILEREQUIRE` on the resulting binary RPMs.

On Fedora 45 with RPM 6.1.0, CPython 3.15 and pylibtextcat3 1.0.0, the extensionless, non-executable Perl hook gained `perl(Digest::SHA)`, `perl(File::Find)`, `perl(strict)` and `perl(warnings)`. The Python file, prose, short input and a copy of the Perl hook outside the selected directory gained no dependencies. Package `Provides` matched across builds. RPM’s path exclusion restored the baseline. The build interpreter must be able to import `textcat` while `RPM_BUILD_ROOT` is set. RPM 6.1 can finish a build after an external generator fails, so the test verifies the resulting package metadata.

[RPM file attribute and generator interface](https://rpm.org/docs/latest/man/rpm-dependency-generators.7) · [Fedora perl-generators](https://packages.fedoraproject.org/pkgs/perl-generators/perl-generators/)
