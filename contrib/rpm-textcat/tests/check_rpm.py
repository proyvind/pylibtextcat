"""Build real RPMs and compare their package and per-file requirements."""
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
EXPECTED = {"perl(Digest::SHA)", "perl(File::Find)", "perl(strict)", "perl(warnings)"}


def query(package, *args):
    return subprocess.check_output(["rpm", "-qp", *args, str(package)], text=True)


def build_packages(directory, definitions, spec="probe.spec.in", sources=HERE / "fixtures"):
    args = ["rpmbuild", "-bb", "--define", f"_topdir {directory}",
            "--define", f"_sourcedir {sources}"]
    if python := os.environ.get("RPM_TEXTCAT_PYTHON"):
        args.extend(["--define", f"_textcat_python {python}"])
    for macro in definitions:
        args.extend(["--define", macro])
    subprocess.run([*args, str(HERE / spec)], check=True)
    return {query(p, "--qf", "%{NAME}"): p for p in directory.glob("RPMS/*/*.rpm")}


def metadata(package):
    rows = query(package, "--qf", r"[%{FILENAMES}\t%{FILEREQUIRE}\n]").splitlines()
    files = {}
    for row in rows:
        path, deps = row.split("\t")
        files[path] = set(deps.split())
    return set(query(package, "--requires").splitlines()), set(query(package, "--provides").splitlines()), files


def build(directory, definitions):
    return metadata(build_packages(directory, definitions)["textcat-generator-probe"])


def check_resources(root):
    prefix = "/usr/share/textcat-formats/"
    provider = prefix + "provider/"
    expected = {prefix + "consumer/view": {provider + "layout.xsl"},
                prefix + "consumer/schema": {provider + "types.rng", provider + "leaf.rng"},
                prefix + "consumer/link": {provider + "start.o", provider + "libaccent.so"}}
    switch = "_textcat_resources_path ^" + prefix
    name = "textcat-formats-probe"
    baseline = build_packages(root / "off", [], "resources.spec.in")
    enabled = build_packages(root / "on", [switch], "resources.spec.in")
    excluded = build_packages(root / "exclude", [switch, "__requires_exclude_from ^" + prefix], "resources.spec.in")
    before, prov, files = metadata(baseline[name])
    external = set.union(*expected.values())
    assert not before & external
    changed = {path: deps | expected.get(path, set()) for path, deps in files.items()}
    assert metadata(enabled[name]) == (before | external, prov, changed)
    assert metadata(enabled[name + "-data"]) == metadata(baseline[name + "-data"])
    assert metadata(excluded[name]) == (before, prov, files)

    # Verify dependency resolution without installing the test packages.
    db = ["rpm", "--dbpath", str(root / "db"), "--define", "_pkgverify_level digest"]
    subprocess.run([*db, "--initdb"], check=True)
    verify = [*db, "-U", "--test"]
    missing = subprocess.run([*verify, enabled[name]], capture_output=True, text=True)
    assert missing.returncode and all(path in missing.stderr for path in external), missing.stderr
    subprocess.run([*verify, enabled[name], enabled[name + "-data"]], check=True)
    print("Verified five cross-package file requirements, same-package suppression, RPM exclusions and transaction resolution.")


def main():
    libexec = subprocess.check_output(["rpm", "--eval", "%{_libexecdir}"], text=True).strip()
    prefix = libexec + "/textcat-probe/"
    target = prefix + "editor's hook"
    enabled = "_textcat_perl_path ^" + prefix
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        check_resources(root / "resource-tests")
        before, base_prov, base_files = build(root / "baseline", [])
        after, prov, files = build(root / "enabled", [enabled])
        filtered = build(root / "excluded", [enabled, "__requires_exclude_from ^" + prefix])
    assert EXPECTED.isdisjoint(before), before
    assert after == before | EXPECTED, (before, after)
    assert prov == base_prov, (base_prov, prov)
    expected_files = dict(base_files)
    expected_files[target] = base_files[target] | EXPECTED
    assert files == expected_files, files
    assert filtered == (before, base_prov, base_files), filtered
    print(f"{target} gained {', '.join(sorted(EXPECTED))}.")
    print("Baseline, package Provides, all control files and the RPM path exclusion verified.")


if __name__ == "__main__":
    main()
