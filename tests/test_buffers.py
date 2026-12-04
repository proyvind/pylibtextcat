import os
from pathlib import Path
import unittest

from textcat import TextCat


class BufferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(os.environ.get("TEXTCAT_DATA", "/usr/share/libexttextcat"))
        cls.classifier = TextCat(path / "fpdb.conf", path)

    def test_utf8_bytes(self):
        sample = "Bokmål er et norsk skriftspråk som mange bruker til daglig. " * 4
        expected = self.classifier.classify(sample)
        self.assertEqual(self.classifier.classify(sample.encode()), expected)
        self.assertEqual(self.classifier.classify(sample + "extra", len(sample.encode())), expected)

    def test_bounds(self):
        sample = b"The English language is spoken around the world."
        with self.assertWarns(UserWarning):
            result = self.classifier.classify(sample, len(sample) + 1)
        self.assertEqual(result, self.classifier.classify(sample))
        with self.assertRaises(ValueError):
            self.classifier.classify(sample, -1)

    def test_failed_reinitialization(self):
        previous = self.classifier.languages
        with self.assertRaises(OSError):
            self.classifier.__init__("/nonexistent/fpdb.conf")
        self.assertEqual(previous, self.classifier.languages)
