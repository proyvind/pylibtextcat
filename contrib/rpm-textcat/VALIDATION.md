# Validation of rpm-textcat-generator 0.2

On 5 December 2026 the generator recovered 748 of 752 expected local file references from a held-out set of 16 Fedora 45 RPMs. It emitted zero extra references. Of the 748 correct references, 744 pointed into the same original binary RPM. The four cross-package references came from the native linker wrappers in `glibc-devel` and resolved to files owned by `glibc`. This distinction matters when deciding whether enabling the generator will change a package transaction.

## Why these three formats

The Fedora 45 x86_64 release and updates filelists reported 71 distinct files matching `/usr/lib/rpm/fileattrs/*.attr` in 47 provider packages. We inspected those attributes and the 12 attributes in the upstream RPM checkout. We found coverage for Perl, QML, CMake and several other formats. We found no attribute that extracted local XSLT imports, RELAX NG schema references or the operands of native GNU ld text wrappers. The ELF and library-symlink attributes select different inputs. This survey covers the repositories and generator interface named here. A distribution or an individual spec can supply additional rules.

The inventory can be repeated on Fedora using DNF5 with the Fedora 45 release and updates repositories enabled.

```sh
dnf --releasever=45 --repo=fedora --repo=updates --setopt=optional_metadata_types=filelists repoquery \
    --file '/usr/lib/rpm/fileattrs/*.attr' --files |
    grep -E '^/usr/lib/rpm/fileattrs/[^/]+[.]attr$' | sort -u
```

[Upstream RPM file attributes at the inspected revision](https://github.com/rpm-software-management/rpm/tree/b87011b8945fa7a323a48a3717598b1b28595357/fileattrs) · [RPM multifile generator interface](https://rpm.org/docs/latest/man/rpm-dependency-generators.7)

## Corpus and results

The unit of measurement is one distinct target path per referring file. Targets were counted before suppressing references owned by the same subpackage. Regular files at different installed paths were evaluated separately. The table gives distinct payload counts so that identical shipped copies are visible.

| Format | Input files | Distinct payloads | Identified by n-grams alone | Identified after structural checks | Correct / expected references | Extra |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| XSLT | 371 | 331 | 326 | 348 | 704 / 708 | 0 |
| RELAX NG XML | 34 | 34 | 29 | 34 | 39 / 39 | 0 |
| GNU ld text wrappers | 7 | 7 | 2 | 7 | 5 / 5 | 0 |

There were 4,083 regular files in total. Of the 3,671 controls, 2,959 had nonempty text-like prefixes. None received a resource label or file requirement. The controls came from the same RPMs, including binutils, ncurses, GSL, libvirt and Texinfo. The figures describe this fixed corpus. It was selected to exercise these formats, so its proportions do not estimate performance across Fedora.

The three training samples in `corpus/` were written for this project. The evaluation reads the Fedora payloads separately. For XML the reference implementation uses libxml2 and namespace-aware XPath. The generator uses Expat. Seven native linker scripts were inspected individually, including five ncurses scripts with search-name operands only. The comparison checks each file and target independently and reports unexpected additions, omissions and labels. Corpus RPM digests and signatures were checked for the recorded run. The manifest pins each file by SHA-256. [Corpus manifest](tests/fedora45.sha256) · [Comparison program](tests/check_corpus.py)

The XML reader abstained on all 23 XSLT documents containing a DTD. Four literal includes occurred in that group, in shipped variants of DocBook’s `autoidx-kimber.xsl` and `autoidx-kosek.xsl`. They use an external parameter entity. Processing stops at the DTD, so these references currently need a packaging decision. XML catalogs, remote URLs, computed imports and linker search names fall outside the expected local-reference count.

## What RPM and the consuming programs did

| Test | Result |
| --- | --- |
| Fedora 42, RPM 4.20.1, CPython 3.13.13, pylibtextcat3 1.0.0 wheel | Unit tests, baseline/enabled/excluded builds, per-file metadata checks and the split-package test transaction passed. |
| Fedora 45, RPM 6.1.0, CPython 3.15.0, pylibtextcat3 1.0.0 and libexttextcat 3.4.9 | The same checks passed. Two additional builds compared six unmodified Fedora files at their original paths. Exactly 11 new per-file requirements appeared and the package Provides matched the baseline. |
| Native consumers, libxslt 1.1.43 with libxml2 2.14.6 and GNU ld 2.44, repeated with libxml2 2.15.4 and GNU ld 2.47 on Fedora 45 | A transformation, a schema validation and a relocatable link each succeeded. Removing the specific input reported by the generator made each operation fail. |

The six-file test checked three includes on DocBook’s `html/chunk.xsl`, one on Yelp’s `db2html.xsl`, two on libvirt’s `cpu.rng`, three on glibc’s `libc.so`, two on its `libm.so` and zero on ncurses’ `libncurses.so`. The test inspects both package Requires and `FILEREQUIRE` for each source file.

A separate spec builds a consumer and a data subpackage. An empty RPM database rejected the consumer alone and listed all five missing file requirements. With both RPMs in the same test transaction it accepted the pair. A selected target in the consumer’s own payload gained no self-requirement. RPM’s path exclusion restored the baseline. The original extensionless Perl-hook regression still produced its four expected module requirements. [RPM build tests](tests/check_rpm.py) · [Real Fedora input assertions](tests/check_corpus_rpm.py) · [Native consumer tests](tests/check_consumers.py)

The four real cross-package paths were `/lib64/libc.so.6`, `/lib64/ld-linux-x86-64.so.2`, `/lib64/libm.so.6` and `/lib64/libmvec.so.1`. The Fedora 45 RPM database named `glibc` as the owner of each. A test transaction with those four file requirements also succeeded on the Fedora 45 x86_64 build host.

## Reproduce

Use a Fedora x86_64 build environment with `rpm-build`, `make`, `perl-generators`, `python3-lxml`, `binutils`, `tar` and the `pylibtextcat3` binding. Fedora's `rpm` package supplies `rpm2archive`. For the corpus preparation use DNF5 with its download command and the Fedora 45 package repositories or place the pinned RPMs in the indicated work directory under `packages/`. Existing downloads are checked against the manifest. For archived builds, use the exact filenames from the manifest to locate them in Fedora Koji.

```sh
cd contrib/rpm-textcat
make check check-consumers
make install
make check-rpm
corpus=$(bash tests/prepare_fedora_corpus.sh "$PWD/build/fedora-corpus")
make check-corpus CORPUS="$corpus"
```

The corpus command reads the extracted files and builds two local comparison RPMs. The generator itself requires neither lxml nor a network connection. The x86_64 linker assertions use Fedora’s native paths. Other architectures and cross-linker sysroots need their own reference sets.
