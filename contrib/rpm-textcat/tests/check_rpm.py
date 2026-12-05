"""Build real RPMs and compare their package and per-file requirements."""
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
EXPECTED = {"perl(Digest::SHA)", "perl(File::Find)", "perl(strict)", "perl(warnings)"}


def query(package, *args):
    return subprocess.check_output(["rpm", "-qp", *args, str(package)], text=True)


def build(directory, definitions):
    args = ["rpmbuild", "-bb", "--define", f"_topdir {directory}",
            "--define", f"_sourcedir {HERE / 'fixtures'}"]
    if python := os.environ.get("RPM_TEXTCAT_PYTHON"):
        args.extend(["--define", f"_textcat_python {python}"])
    for macro in definitions:
        args.extend(["--define", macro])
    subprocess.run([*args, str(HERE / "probe.spec.in")], check=True)
    package, = directory.glob("RPMS/*/*.rpm")
    rows = query(package, "--qf", r"[%{FILENAMES}\t%{FILEREQUIRE}\n]").splitlines()
    files = {}
    for row in rows:
        path, deps = row.split("\t")
        files[path] = set(deps.split())
    return set(query(package, "--requires").splitlines()), set(query(package, "--provides").splitlines()), files


def main():
    libexec = subprocess.check_output(["rpm", "--eval", "%{_libexecdir}"], text=True).strip()
    prefix = libexec + "/textcat-probe/"
    target = prefix + "editor's hook"
    enabled = "_textcat_perl_path ^" + prefix
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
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
