"""Check exact Requires on real distribution files before and after enabling the generator."""
import argparse
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from check_rpm import build_packages, metadata


DOC = "/usr/share/sgml/docbook/xsl-stylesheets-1.79.2/html/"
VIRT = "/usr/share/libvirt/schemas/"
YELP = "/usr/share/yelp-xsl/xslt/docbook/html/"
FILES = {
    ("docbook-style-xsl", DOC + "chunk.xsl"): {DOC + p for p in ["docbook.xsl", "chunk-common.xsl", "chunk-code.xsl"]},
    ("yelp-xsl", YELP + "db2html.xsl"): {YELP + "db2xhtml.xsl"},
    ("libvirt-libs", VIRT + "cpu.rng"): {VIRT + "basictypes.rng", VIRT + "cputypes.rng"},
    ("glibc-devel", "/usr/lib64/libc.so"): {"/lib64/libc.so.6", "/usr/lib64/libc_nonshared.a", "/lib64/ld-linux-x86-64.so.2"},
    ("glibc-devel", "/usr/lib64/libm.so"): {"/lib64/libm.so.6", "/lib64/libmvec.so.1"},
    ("ncurses-devel", "/usr/lib64/libncurses.so"): set(),
}


def main(corpus):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for package, name in FILES:
            relative = name.lstrip("/")
            dest = root / "payload" / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            copyfile(corpus / package / relative, dest)
        def build(key, definitions):
            packages = build_packages(root / key, definitions, "corpus.spec.in", sources=root)
            return metadata(packages["textcat-fedora-corpus-probe"])
        before, prov, paths = build("baseline", [])
        after, new_prov, actual = build("enabled", ["_textcat_resources_path ^/usr/"])
    expected = {path: deps.copy() for path, deps in paths.items()}
    for (_, path), deps in FILES.items():
        assert paths[path].isdisjoint(deps), (path, paths[path])
        expected[path].update(deps)
    assert actual == expected, actual
    assert after == before | set.union(*FILES.values())
    assert new_prov == prov
    print(f"Verified {sum(map(len, FILES.values()))} per-file requirements on {len(FILES)} original Fedora files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    main(parser.parse_args().corpus)
