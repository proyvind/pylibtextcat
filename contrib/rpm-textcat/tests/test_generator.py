import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from textcat import TextCat

import rpm_textcat
from train import train


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
CORPUS = HERE.parent / "corpus"


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.db = self.work / "profiles"
        train(CORPUS, self.db)
        self.cat = TextCat(self.db / "fpdb.conf", self.db, utf8_aware=False)

    def test_four_unseen_inputs(self):
        for filename, label in [("perl-hook", "perl"), ("python-hook", "python"),
                                ("shell-hook", "shell"), ("notes", "prose")]:
            with self.subTest(label=label):
                self.assertEqual(rpm_textcat.identify(self.cat, (FIXTURES / filename).read_bytes()), label)

    def test_abstain(self):
        perl = (FIXTURES / "perl-hook").read_bytes()
        for sample in [b"", b"use Test;", perl + b"\0", b"x" * 1200,
                       b'{"nonce":"xxxx","key":[0,1,2,3],"x":{}}' * 25]:
            self.assertIsNone(rpm_textcat.identify(self.cat, sample))

    def test_ambiguous_profiles(self):
        corpus = self.work / "duplicate"
        corpus.mkdir()
        for label in ("one", "two"):
            shutil.copy(CORPUS / "perl.txt", corpus / (label + ".txt"))
        train(corpus, self.db)
        both = TextCat(self.db / "fpdb.conf", self.db, utf8_aware=False)
        self.assertIsNone(rpm_textcat.identify(both, (FIXTURES / "perl-hook").read_bytes()))

    def test_sample_bounds_and_special_files(self):
        regular = self.work / "regular"
        regular.write_bytes(b"a" * (rpm_textcat.SAMPLE_BYTES + 1000))
        with rpm_textcat.regular_file(regular) as fd:
            self.assertEqual(os.pread(fd, rpm_textcat.SAMPLE_BYTES, 0), b"a" * rpm_textcat.SAMPLE_BYTES)
        link, fifo = self.work / "alias", self.work / "fifo"
        link.symlink_to(regular)
        os.mkfifo(fifo)
        for path in [link, fifo, self.work, self.work / "missing"]:
            with rpm_textcat.regular_file(path) as fd:
                self.assertIsNone(fd)

    def invoke(self, args, paths):
        return subprocess.run(
            [sys.executable, str(HERE.parent / "rpm_textcat.py"), "--profiles", str(self.db), *args],
            input=b"".join(os.fsencode(path) + b"\n" for path in paths), capture_output=True)

    def test_multifile_order_and_filtering(self):
        second = self.work / "name with spaces"
        shutil.copy(FIXTURES / "perl-hook", second)
        selected = [FIXTURES / "perl-hook", second]
        command = 'import sys; print("perl(Test)") if sys.stdin.buffer.readline() else sys.exit(1)'
        args = ["generate", "perl", sys.executable, "-c", command]
        result = self.invoke(args, [selected[0], FIXTURES / "python-hook", selected[1], FIXTURES / "notes"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"".join(b";" + os.fsencode(p) + b"\nperl(Test)\n" for p in selected))

    def test_child_failure_keeps_stdout_empty(self):
        second = self.work / "second"
        shutil.copy(FIXTURES / "perl-hook", second)
        command = ('import sys; path = sys.stdin.buffer.readline(); print("perl(Test)"); '
                   'sys.exit(3 if path.rstrip().endswith(b"second") else 0)')
        result = self.invoke(["generate", "perl", sys.executable, "-c", command], [FIXTURES / "perl-hook", second])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")

    def test_content_only_extractor_gets_an_open_file(self):
        path = self.work / "editor's hook"
        shutil.copy(FIXTURES / "perl-hook", path)
        command = ('import sys; path = sys.stdin.buffer.readline().splitlines()[0]; '
                   'assert path.startswith(b"/proc/self/fd/"); '
                   'assert b"Digest::SHA" in open(path, "rb").read(); print("perl(Digest::SHA)")')
        result = self.invoke(["generate", "--by-fd", "perl", sys.executable, "-c", command], [path])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b";" + os.fsencode(path) + b"\nperl(Digest::SHA)\n")

    def test_empty_or_framed_child_output(self):
        for statement, ok in [('pass', True), ('print(";/unexpected/path")', False)]:
            command = 'import sys; sys.stdin.buffer.read(); ' + statement
            result = self.invoke(["generate", "perl", sys.executable, "-c", command], [FIXTURES / "perl-hook"])
            self.assertEqual(result.returncode == 0, ok)
            self.assertEqual(result.stdout, b"")

    def test_missing_command_and_unknown_label(self):
        for args in [["generate", "perl"], ["generate", "per1", "/bin/cat"]]:
            result = self.invoke(args, [])
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
