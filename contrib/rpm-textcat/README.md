# RPM dependency generation for text resources

`rpm-textcat-generator` 0.2 discovers files that an installed stylesheet, XML schema or native linker input needs. A libvirt schema that includes `basictypes.rng`, for example, can acquire a file requirement on `/usr/share/libvirt/schemas/basictypes.rng`. If a distribution moves that file to another subpackage, RPM can resolve the dependency by file ownership.

This is an opt-in build helper for RPM 4.20 and later, implemented with the Python 3 binding from `pylibtextcat3`. The binding and this add-on have separate versions. The helper runs during the package build. Generated dependencies refer to the resources consumed on the target system.

## Select files in a spec

Choose an installed path containing resources that the application actually loads. Include extensionless files when appropriate. For example, an application shipping stylesheets and schemas could use the following declarations.

```spec
%global _textcat_resources_path ^%{_datadir}/myapp/(transforms|schemas)/
BuildRequires: rpm-textcat-generator >= 0.2
```

For a native SDK that installs textual linker wrappers alongside shared libraries, a narrower choice is `%global _textcat_resources_path ^%{_libdir}/my-sdk/[^/]+[.]so$`. With the macro unset, the attribute selects no files. `%__requires_exclude_from` works as usual.

| Input | File references extracted |
| --- | --- |
| XSLT stylesheet, transform or package | Literal `href` on top-level `xsl:include` and `xsl:import`. Relative references use the installed stylesheet path and inherited `xml:base`. |
| RELAX NG schema in XML syntax | `include` in a grammar and `externalRef` in patterns, including a standalone `externalRef`. The reader checks the namespace and ignores foreign annotations. |
| Native GNU ld text wrapper | Absolute inputs of `INPUT` and `GROUP`, including nested `AS_NEEDED`, and absolute `INCLUDE` directives. A libc linker wrapper can therefore require the actual shared library and startup archive named in the file. |

The generator emits sorted, distinct file requirements for each referring file using RPM’s multifile protocol. It suppresses targets in the same subpackage’s input batch. A target that exists in the buildroot can still belong to a sibling subpackage. Each subpackage is processed separately. A target outside the selected batch can appear as a requirement satisfied by its own package.

## What the generator can establish

pylibtextcat3 compares the first 8 KiB to independently trained n-gram profiles. An XML namespace or an initial GNU ld directive can identify a short input for which the fingerprint is inconclusive. A format reader then checks the complete document or supported linker grammar before emitting requirements. The helper reads regular files up to 4 MiB and skips symlinks, special files and malformed input. The XML reader supports UTF-8 and BOM-marked UTF-16.

XML references must resolve to a literal local file path that RPM can represent. The reader skips network URLs, query strings, fragments, conditional XSLT imports, dynamic references and XML documents with a DTD. It does not load catalogs or external entities. RELAX NG compact syntax and runtime XPath calls such as `document()` are outside the supported grammar.

The linker reader is for native builds. Archive search names, relative operands, sysroot substitutions and full section-layout scripts require linker context. A wrapper such as `INPUT(-lncursesw)` is recognisable and generates zero file requirements. Cross-toolchain packages should leave their sysroot wrappers outside the selected paths.

## Build and verify

Use `make`, RPM build tools and `pylibtextcat3` 1.0 or later on the build host. From the root of this Git checkout, with the build dependencies installed, build the standalone RPM as follows.

```sh
src=$(rpm --eval '%{_sourcedir}')
mkdir -p "$src"
git archive --format=tar.gz --prefix=rpm-textcat-generator-0.2/ \
    -o "$src/rpm-textcat-generator-0.2.tar.gz" HEAD
rpmbuild -ba contrib/rpm-textcat/rpm-textcat-generator.spec
```

For development, run the following from `contrib/rpm-textcat`. The consumer tests use Python lxml, GNU as and GNU ld. The RPM integration tests require the installed file attributes and Fedora’s `perl-generators` for the compatibility test. `make install` honours `DESTDIR` and `RPMCONFIGDIR` for staged installs.

```sh
make check check-consumers
make install
make check-rpm
```

A build host using a dedicated wheel installation can set `PYTHON=/opt/rpm-textcat/bin/python` for make. Set `%global _textcat_python /opt/rpm-textcat/bin/python` in consuming specs, and `RPM_TEXTCAT_PYTHON=/opt/rpm-textcat/bin/python` for the RPM integration tests. The interpreter must be able to import `textcat` inside the build environment.

The held-out corpus, baseline package builds, transaction tests and known misses are documented with reproduction commands. [Validation on Fedora 42 and 45](VALIDATION.md)

## Inspect individual inputs

The following uses the installed package. Supply one on-disk filename per line. In `file-requires` mode the buildroot determines the installed path of each input.

```sh
rpmcfg=$(rpm --eval '%{_rpmconfigdir}')
printf '%s\n' "$PWD/root/usr/share/myapp/schemas/main" | "$rpmcfg/rpm-textcat" identify
printf '%s\n' "$PWD/root/usr/share/myapp/schemas/main" | \
    "$rpmcfg/rpm-textcat" file-requires --buildroot "$PWD/root"
```

`identify` prints the label, a tab and the input path. A question mark marks an abstention. The raw fingerprint requires a single candidate, at least 96 bytes, 48 distinct n-grams and a mean rank distance of at most 330. To supply different profiles, run `python3 train.py /path/to/corpora /path/to/profiles` and pass `--profiles /path/to/profiles` before the subcommand. The trainer expects one representative `.txt` file per label and at least two competing labels.

## Extensionless Perl hooks

The adapter from 0.1 remains available for applications that load non-executable Perl hooks detected as `text/plain`. It delegates dependency extraction to Fedora’s `perl.req`. Packages using this separate attribute need both build requirements.

```spec
%global _textcat_perl_path ^%{_libexecdir}/myapp/hooks/[^/]+$
BuildRequires: rpm-textcat-generator
BuildRequires: perl-generators
```

Custom multifile attributes can use `rpm-textcat generate LABEL COMMAND [ARG ...]`. The command receives one filename on standard input and returns one dependency per line. Use `generate --by-fd` for content-only extractors on Linux. Output is retained until every selected invocation succeeds.

[RPM dependency generators](https://rpm.org/docs/latest/man/rpm-dependency-generators.7) · [Fedora perl-generators](https://packages.fedoraproject.org/pkgs/perl-generators/perl-generators/)
