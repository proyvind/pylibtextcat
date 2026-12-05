#!/usr/bin/python3
"""Select RPM dependency extractors by the contents of text files."""
import argparse
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import subprocess
import sys

from textcat import ShortException, TextCat, UnknownException, create_fingerprint
from rpm_textcat_resources import RESOURCE_LABELS, resource_result, text_prefix


SAMPLE_BYTES = 8192
MIN_BYTES = 96
MIN_NGRAMS = 48
MAX_MEAN_DISTANCE = 330


@contextmanager
def regular_file(path):
    try:
        regular = stat.S_ISREG(os.lstat(path).st_mode)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW) if regular else None
    except FileNotFoundError:
        fd = None  # RPM may list a ghost file absent from the buildroot.
    except OSError as error:
        if error.errno != errno.ELOOP:
            raise
        fd = None
    if fd is None:
        yield None
        return
    try:
        yield fd if stat.S_ISREG(os.fstat(fd).st_mode) else None
    finally:
        os.close(fd)


def identify(classifier, sample):
    if len(sample) < MIN_BYTES or any(c < 32 and c not in b"\t\n\r\f" for c in sample):
        return None
    try:
        matches = classifier.classify_ranked(sample)
        if len(matches) != 1:
            return None
        label, distance = matches[0]
        count = create_fingerprint(sample, utf8_aware=False).count(b"\n")
    except (ShortException, UnknownException):
        return None
    if count < MIN_NGRAMS or distance > MAX_MEAN_DISTANCE * count:
        return None
    return label


def inspect_file(classifier, fd, installed):
    raw = os.pread(fd, SAMPLE_BYTES, 0)
    sample = text_prefix(raw)
    label = identify(classifier, sample)
    result = resource_result(fd, installed, raw, sample, label)
    if result is not None and (result[0] is None or result[0] in classifier.languages):
        return result
    return (None if label in RESOURCE_LABELS else label), set()


def file_requires(classifier, paths, buildroot):
    if not buildroot or not os.path.isabs(buildroot):
        raise ValueError("file-requires needs an absolute RPM_BUILD_ROOT or --buildroot")
    root = Path(buildroot)
    installed = {}
    for path in paths:
        disk = Path(os.fsdecode(path))
        if ".." in disk.parts or not disk.is_relative_to(root):
            raise ValueError(f"path outside buildroot: {disk}")
        installed[path] = "/" + disk.relative_to(root).as_posix()
    # RPM invokes a multifile generator separately for each binary subpackage.
    owned = set(installed.values())
    output = bytearray()
    for path, name in installed.items():
        with regular_file(path) as fd:
            if fd is None:
                continue
            _, requirements = inspect_file(classifier, fd, name)
        external = sorted(requirements - owned)
        if external:
            output.extend(b";" + path + b"\n")
            for dependency in external:
                output.extend(dependency.encode("ascii") + b"\n")
    return output


def generate(classifier, paths, label, command, by_fd):
    # Buffer until every selected single-file extractor has succeeded.
    output = bytearray()
    for path in paths:
        with regular_file(path) as fd:
            if fd is None:
                continue
            actual, _ = inspect_file(classifier, fd, os.path.abspath(os.fsdecode(path)))
            if actual != label:
                continue
            inherited = (fd,) if by_fd else ()
            input_path = f"/proc/self/fd/{fd}".encode() if by_fd else path
            result = subprocess.run(command, input=input_path + b"\n", pass_fds=inherited,
                                    stdout=subprocess.PIPE, check=True)
        deps = [line for line in result.stdout.splitlines() if line]
        if any(line.startswith(b";") or b"\0" in line for line in deps):
            raise ValueError("extractor must emit single-file RPM dependency lines")
        if deps:
            output.extend(b";" + path + b"\n")
            for dep in deps:
                output.extend(dep + b"\n")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=Path(__file__).with_name("textcat-profiles"))
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("identify", help="print the label or ? and each input path")
    resources = sub.add_parser("file-requires", help="extract installed file requirements from resource formats")
    resources.add_argument("--buildroot", default=os.environ.get("RPM_BUILD_ROOT"))
    generator = sub.add_parser("generate", help="run an RPM single-file extractor for a matching label")
    generator.add_argument("--by-fd", action="store_true", help="give a content-only extractor an open file descriptor path")
    generator.add_argument("label")
    generator.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        paths = [line.removesuffix(b"\n") for line in sys.stdin.buffer]
        classifier = TextCat(args.profiles / "fpdb.conf", args.profiles, utf8_aware=False)
        if len(classifier.languages) < 2:
            parser.error("at least two competing profiles are required")
        if args.mode == "file-requires":
            sys.stdout.buffer.write(file_requires(classifier, paths, args.buildroot))
        elif args.mode == "generate":
            if args.label not in classifier.languages or not args.command:
                parser.error("specify a known profile label and an extractor command")
            sys.stdout.buffer.write(generate(classifier, paths, args.label, args.command, args.by_fd))
        else:
            for path in paths:
                with regular_file(path) as fd:
                    label = inspect_file(classifier, fd, os.path.abspath(os.fsdecode(path)))[0] if fd is not None else None
                label = label or "?"
                sys.stdout.buffer.write(label.encode("utf-8") + b"\t" + path + b"\n")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"rpm-textcat: {error}\n")


if __name__ == "__main__":
    main()
