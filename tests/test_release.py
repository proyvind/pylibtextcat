import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from textcat import TextCat, UnknownException, create_fingerprint

SAMPLE = ("På stasjonen venter barna på toget. Snøen ligger lenge langs veien til "
          "fjellet, og det er fint å gå på ski når været er godt.")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        self.config = self.data / "fpdb.conf"
        self.model = self.data / "model.lm"
        self.model.write_bytes(create_fingerprint(SAMPLE))
        self.config.write_text("model.lm sample\n", encoding="ascii")

    def test_small_distances(self):
        grams = self.model.read_bytes().splitlines()
        for offset in (0, 1, 16, 17):
            with self.subTest(offset=offset):
                profile = grams.copy()
                profile[0], profile[offset] = profile[offset], profile[0]
                self.model.write_bytes(b"\n".join(profile) + b"\n")
                cat = TextCat(self.config, self.data)
                match = [("sample", 2 * offset)]
                self.assertEqual(cat.classify_ranked(SAMPLE), match)
                self.assertEqual(cat.classify_many([SAMPLE], ranked=True), [match])

    def test_ambiguity_and_empty_selection(self):
        names = [f"label{i}" for i in range(7)]
        self.config.write_text("".join(f"model.lm {name}\n" for name in names), encoding="ascii")
        cat = TextCat(self.config, self.data)
        for count in (0, 1, 2, 5, 6, 7):
            selection = names[-count:] if count else []
            cat.enabled_languages = selection
            if 1 <= count <= 5:
                self.assertCountEqual(cat.classify_ranked(SAMPLE), [(s, 0) for s in selection])
            else:
                with self.assertRaises(UnknownException):
                    cat.classify(SAMPLE)

    def test_default_override_and_options(self):
        with patch.dict(os.environ, TEXTCAT_DATA=str(self.data)):
            cat = TextCat.from_default(enabled_languages="sample", min_document_size=5)
            self.assertEqual(cat.min_document_size, 5)
            self.assertEqual(cat.classify(SAMPLE), ["sample"])
        with patch.dict(os.environ, TEXTCAT_DATA=str(self.data / "missing")):
            with self.assertRaises(OSError):
                TextCat.from_default()

    def test_embedded_nul_in_consumed_input(self):
        cat = TextCat(self.config, self.data)
        for value in (SAMPLE + "\0tail", SAMPLE.encode() + b"\0tail"):
            for fn in (create_fingerprint, cat.classify, cat.classify_ranked):
                with self.assertRaisesRegex(ValueError, "embedded NUL"):
                    fn(value)
            self.assertEqual(cat.classify(value, len(SAMPLE.encode())), ["sample"])
            with self.assertRaisesRegex(ValueError, r"buffers\[1\]"):
                cat.classify_many([SAMPLE, value], errors="return")
