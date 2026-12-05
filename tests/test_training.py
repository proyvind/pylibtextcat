import os
import shutil
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from textcat import ShortException, TextCat, create_fingerprint


ENGLISH = (
    "The first train leaves the station early every morning. "
    "The driver checks the signals before taking the passengers through the valley. "
    "Travellers wait on the platform for the next train to the coast. "
)
NORWEGIAN = (
    "På fjellet ligger snøen lenge etter at våren har kommet til bygda. "
    "Når elva stiger, trekker ørreten opp mot vannet, og småfuglene kommer tilbake. "
    "Langs stien vokser det blåbær, og om høsten plukker vi de modne bærene. "
)
CREATEFP = os.environ.get("TEXTCAT_CREATEFP") or shutil.which("createfp")


class TrainingTests(unittest.TestCase):
    @unittest.skipUnless(CREATEFP, "upstream createfp is unavailable")
    def test_upstream_output(self):
        for corpus, utf8 in ((ENGLISH.encode(), True), (NORWEGIAN.encode(), True),
                             (NORWEGIAN.encode(), False), (NORWEGIAN.encode("latin-1"), False)):
            with self.subTest(utf8=utf8, corpus=corpus[:20]):
                command = [CREATEFP] if utf8 else [CREATEFP, "--no-utf8"]
                reference = subprocess.run(command, input=corpus, capture_output=True,
                                           check=True).stdout
                self.assertEqual(create_fingerprint(corpus, utf8_aware=utf8), reference)

    def test_train_load_and_classify(self):
        training = {"nb": NORWEGIAN, "en": ENGLISH}
        held_out = ["Tidlig om våren hører vi småfuglene i bygda og ser snøen på fjellet.",
                    "Several passengers are waiting on the platform for the next train."]
        with TemporaryDirectory() as directory:
            data = Path(directory)
            for name, corpus in training.items():
                (data / f"{name}.lm").write_bytes(create_fingerprint(corpus))
            config = data / "fpdb.conf"
            config.write_text("nb.lm nb\nen.lm en\n", encoding="ascii")
            classifier = TextCat(config, data)
            self.assertEqual(classifier.classify_many(held_out), [["nb"], ["en"]])

    def test_limits_and_types(self):
        for count in (1, 12, 80):
            with self.subTest(count=count):
                profile = create_fingerprint(ENGLISH, max_ngrams=count)
                self.assertIsInstance(profile, bytes)
                self.assertTrue(profile.endswith(b"\n"))
                self.assertEqual(len(profile.splitlines()), count)
        self.assertEqual(create_fingerprint(NORWEGIAN), create_fingerprint(NORWEGIAN.encode()))
        self.assertNotEqual(create_fingerprint(NORWEGIAN),
                            create_fingerprint(NORWEGIAN, utf8_aware=False))
        for options in ({"max_ngrams": 0}, {"max_ngrams": 401}, {"min_document_size": 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                create_fingerprint(ENGLISH, **options)
        for text, options in (([], {}), (ENGLISH, {"utf8_aware": 1}),
                              (ENGLISH, {"max_ngrams": 1.5})):
            with self.subTest(options=options), self.assertRaises(TypeError):
                create_fingerprint(text, **options)

    def test_short_and_embedded_nul(self):
        for value, minimum in ((b"", 1), (b"hello", 6), (b" " * 100, 40)):
            with self.subTest(value=value), self.assertRaises(ShortException):
                create_fingerprint(value, min_document_size=minimum)
        for text in ("before\x00after", b"before\x00after"):
            with self.assertRaisesRegex(ValueError, "embedded NUL"):
                create_fingerprint(text)

    def test_parallel_training(self):
        corpora = [ENGLISH, NORWEGIAN, ENGLISH + NORWEGIAN] * 6
        expected = [create_fingerprint(corpus) for corpus in corpora]
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(create_fingerprint, corpora)), expected)
