"""Compare the generator with XPath and hand-checked GNU ld inputs on the pinned Fedora corpus."""
import argparse
from collections import Counter
import json
from hashlib import sha256
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

from lxml import etree
from textcat import TextCat

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import rpm_textcat as generator


XSL = "http://www.w3.org/1999/XSL/Transform"
RNG = "http://relaxng.org/ns/structure/1.0"
# Reviewed against the seven original scripts in glibc-devel and ncurses-devel.
LD = {
    ("glibc-devel", "/usr/lib64/libc.so"): {"/lib64/libc.so.6", "/usr/lib64/libc_nonshared.a", "/lib64/ld-linux-x86-64.so.2"},
    ("glibc-devel", "/usr/lib64/libm.so"): {"/lib64/libm.so.6", "/lib64/libmvec.so.1"},
}
for name in ("libcurses", "libcursesw", "libncurses", "libncursesw", "libtermcap"):
    LD["ncurses-devel", f"/usr/lib64/{name}.so"] = set()


def reference(package, name, path, sample):
    if (package, name) in LD:
        return "ldscript", LD[package, name], False
    if not sample.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        return None, set(), False
    base = Path(name).as_uri()
    try:
        with path.open("rb") as stream:
            doc = etree.parse(stream, etree.XMLParser(load_dtd=False, resolve_entities=False, no_network=True), base_url=base)
    except (etree.XMLSyntaxError, OSError):
        return None, set(), False
    root = doc.getroot()
    ns = etree.QName(root).namespace
    if ns == XSL and etree.QName(root).localname in {"stylesheet", "transform", "package"}:
        label = "xslt"
        nodes = root.xpath("x:import[@href] | x:include[@href]", namespaces={"x": XSL})
    elif ns == RNG:
        label = "relaxng"
        nodes = root.xpath("descendant-or-self::r:include[@href] | descendant-or-self::r:externalRef[@href]",
                           namespaces={"r": RNG})
    else:
        return None, set(), False
    refs = set()
    for node in nodes:
        parents = [node, *node.iterancestors()]
        if label == "xslt" and (any("use-when" in p.attrib for p in parents) or "_href" in node.attrib):
            continue
        if label == "relaxng" and any(etree.QName(p).namespace != ns for p in parents):
            continue
        href = node.get("href").strip()
        if not href or any(c in href for c in "{}?#"):
            continue
        url = urlsplit(urljoin(node.base or base, href))
        path = unquote(url.path)
        if url.scheme == "file" and url.netloc in ("", "localhost") and re.fullmatch(r"/[a-zA-Z0-9_+@./~-]+", path) and not path.endswith("/"):
            refs.add(path)
    return label, refs, bool(doc.docinfo.doctype)


def run(root, profiles):
    manifest = (HERE / "fedora45.sha256").read_text().splitlines()
    expected_packages = {line.split()[1].rsplit("-", 2)[0] for line in manifest}
    packages = sorted(p for p in root.iterdir() if p.is_dir())
    if {p.name for p in packages} != expected_packages:
        raise SystemExit("Expected one directory per package in tests/fedora45.sha256")
    classifier = TextCat(profiles / "fpdb.conf", profiles, utf8_aware=False)
    totals = Counter()
    results = {label: Counter() for label in ("xslt", "relaxng", "ldscript")}
    distinct = {label: set() for label in results}
    errors = []
    outside = Counter()
    for package in packages:
        for path in sorted(package.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            name = "/" + path.relative_to(package).as_posix()
            with path.open("rb") as source:
                sample = source.read(generator.SAMPLE_BYTES)
                native = generator.identify(classifier, sample)
                label, refs = generator.inspect_file(classifier, source.fileno(), name)
            expected, wanted, dtd = reference(package.name, name, path, sample)
            totals["files"] += 1
            if expected:
                row = results[expected]
                distinct[expected].add(sha256(path.read_bytes()).digest())
                row["files"] += 1
                row["native_label"] += native == expected
                row["verified_label"] += label == expected
                row["dtd"] += dtd
                row["expected_edges"] += len(wanted)
                row["correct_edges"] += len(wanted & refs)
                for target in wanted & refs:
                    member = package / target.lstrip("/")
                    if member.is_symlink() or member.is_file():
                        totals["references_with_target_in_same_fedora_rpm"] += 1
                    else:
                        outside[target] += 1
                row["missed_edges"] += len(wanted - refs)
                row["extra_edges"] += len(refs - wanted)
                if (label != expected or wanted != refs) and not (dtd and label not in results and not refs):
                    errors.append((package.name, name, label, sorted(wanted - refs), sorted(refs - wanted)))
            else:
                totals["controls"] += 1
                totals["controls_with_text_prefix"] += bool(sample) and all(c >= 32 or c in b"\t\n\r\f" for c in sample)
                totals["wrong_resource_labels"] += label in results
                totals["control_edges"] += len(refs)
                if refs or label in results:
                    errors.append((package.name, name, label, sorted(refs)))
    for label, digests in distinct.items():
        results[label]["unique_payloads"] = len(digests)
    print(json.dumps({"totals": totals, "formats": results, "targets_outside_original_binary_rpm": outside,
                      "unexpected": errors[:25]}, indent=2))
    if not all(row["files"] for row in results.values()) or not totals["controls"] or errors:
        raise SystemExit("Missing coverage or unexpected differences from the independent reference")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="one extracted directory per Fedora package, named by RPM NAME")
    parser.add_argument("--profiles", type=Path, default=HERE.parent / "build/textcat-profiles")
    args = parser.parse_args()
    run(args.root, args.profiles)
