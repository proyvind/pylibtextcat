import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from textcat import ShortException, TextCat, UnknownException


DATA = Path(os.environ.get("TEXTCAT_DATA", "/usr/share/libexttextcat"))
ENGLISH = "The English language is spoken around the world."
NORWEGIAN = "Dette er ganske så norsk, men også litt dansk."
NOISE = ("asdfasdfsafdasdf8uasdf89as7dfasfja89sdf7as89df7as9"
         " 8df7ausf98masdfasdfafasklfjxajamsdfj")


def classifier(**options):
    return TextCat(DATA / "fpdb.conf", DATA, **options)


class ProfileTests(unittest.TestCase):
    def test_custom_database_names_and_duplicates(self):
        with TemporaryDirectory() as directory:
            config = Path(directory) / "profiles.conf"
            config.write_text("en.lm articles\nnb.lm letters\nnn.lm letters\n",
                              encoding="utf-8")
            cat = TextCat(config, DATA, enabled_languages=["letters", "letters"])
            self.assertEqual(cat.languages, ["articles", "letters", "letters"])
            self.assertEqual(cat.enabled_languages, ["letters", "letters"])
            cat.enabled_languages = "articles"
            self.assertEqual(cat.classify(ENGLISH), ["articles"])

    def test_select_and_restore(self):
        names = {"en--utf8", "nb--utf8"}
        cat = classifier(enabled_languages=(name for name in names))
        self.assertEqual(cat.enabled_languages, [n for n in cat.languages if n in names])
        cat.enabled_languages = "en--utf8"
        self.assertEqual(cat.classify(ENGLISH), ["en--utf8"])
        cat.enabled_languages = []
        self.assertEqual(cat.enabled_languages, [])
        with self.assertRaises(UnknownException):
            cat.classify(ENGLISH)
        cat.enabled_languages = None
        self.assertEqual(cat.enabled_languages, cat.languages)

    def test_selection_is_atomic(self):
        cat = classifier(enabled_languages=["nb--utf8"])

        def interrupted():
            yield "en--utf8"
            raise RuntimeError("interrupted selection")

        for selection, error in [(["en--utf8", "missing"], ValueError),
                                 (["en--utf8", 1], TypeError),
                                 (b"en--utf8", TypeError),
                                 (interrupted(), RuntimeError)]:
            with self.subTest(error=error), self.assertRaises(error):
                cat.enabled_languages = selection
            self.assertEqual(cat.enabled_languages, ["nb--utf8"])

    def test_minimum_size_and_reinitialization(self):
        cat = classifier(min_document_size=40, enabled_languages="en--utf8")
        self.assertEqual(cat.min_document_size, 40)
        with self.assertRaises(ShortException):
            cat.classify_ranked(ENGLISH, size=39)
        self.assertEqual(cat.classify(ENGLISH), ["en--utf8"])
        for value, error in [(0, ValueError), (-1, ValueError), (1.5, TypeError),
                             (2**40, OverflowError)]:
            with self.subTest(value=value), self.assertRaises(error):
                cat.min_document_size = value
            self.assertEqual(cat.min_document_size, 40)
        with self.assertRaises(ValueError):
            cat.__init__(DATA / "fpdb.conf", DATA, min_document_size=1,
                         enabled_languages=["missing"])
        self.assertEqual(cat.min_document_size, 40)
        self.assertEqual(cat.enabled_languages, ["en--utf8"])
        cat.min_document_size = 1000
        with self.assertRaises(ShortException):
            cat.classify(ENGLISH)
        cat.min_document_size = 1
        self.assertEqual(cat.classify(ENGLISH), ["en--utf8"])

    def test_score_order_and_byte_limit(self):
        cat = classifier()
        ranked = cat.classify_ranked(NORWEGIAN)
        names, distances = zip(*ranked)
        self.assertEqual(list(names), cat.classify(NORWEGIAN))
        self.assertGreater(len(ranked), 1)
        self.assertTrue(all(type(d) is int and d >= 0 for d in distances))
        self.assertEqual(list(distances), sorted(distances))
        raw = NORWEGIAN.encode("utf-8")
        self.assertEqual(cat.classify_ranked(raw + b" extra", len(raw)), ranked)
        with self.assertWarns(UserWarning):
            self.assertEqual(cat.classify_ranked(raw, 2**100), ranked)
        with self.assertRaises(ShortException):
            cat.classify_ranked(b"")
        with self.assertRaises(UnknownException):
            cat.classify_ranked(NOISE)

    def test_utf8_and_byte_profiles(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            text = "é" * 60
            raw = text.encode("utf-8")
            sizes = range(1, 6)
            profiles = {
                "characters": [("é" * n).encode("utf-8") for n in sizes],
                "utf8-bytes": [raw[start:start + n] for n in sizes for start in (0, 1)],
                "latin1-bytes": [bytes([0xe9]) * n for n in sizes],
            }
            for name, grams in profiles.items():
                (data / f"{name}.lm").write_bytes(b"\n".join(grams) + b"\n")
            config = data / "test.conf"
            config.write_text("".join(f"{name}.lm {name}\n" for name in profiles),
                              encoding="ascii")
            cat = TextCat(config, data)
            self.assertIs(cat.utf8_aware, True)
            self.assertEqual(cat.classify(text)[0], "characters")
            cat.utf8_aware = False
            self.assertIs(cat.utf8_aware, False)
            results = cat.classify_many([raw, text.encode("latin-1")])
            self.assertEqual([matches[0] for matches in results],
                             ["utf8-bytes", "latin1-bytes"])
            self.assertEqual(TextCat(config, data, utf8_aware=False).classify(raw), results[0])
            for value in (None, 1, "false"):
                with self.subTest(value=value), self.assertRaises(TypeError):
                    cat.utf8_aware = value
            self.assertIs(cat.utf8_aware, False)
            cat.utf8_aware = True
            self.assertEqual(cat.classify_ranked(raw)[0][0], "characters")

    def test_concurrent_readers_and_selection(self):
        first, second = ["en--utf8"], ["nb--utf8"]
        cat = classifier(enabled_languages=first)
        start = Barrier(3)

        def change():
            start.wait()
            for _ in range(40):
                cat.enabled_languages = second
                cat.enabled_languages = first

        def read():
            start.wait()
            for _ in range(40):
                self.assertIn(cat.enabled_languages, (first, second))
                self.assertIn(cat.classify(ENGLISH), (first, second))

        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(fn) for fn in (change, read, read)]
            for future in futures:
                future.result()


class BatchTests(unittest.TestCase):
    def test_matches_single_calls(self):
        cat = classifier()
        texts = [ENGLISH, NORWEGIAN.encode("utf-8"), ENGLISH.encode("ascii")]
        self.assertEqual(cat.classify_many(iter(texts)), [cat.classify(t) for t in texts])
        self.assertEqual(cat.classify_many(iter(texts), ranked=True),
                         [cat.classify_ranked(t) for t in texts])
        self.assertEqual(cat.classify_many(iter(())), [])

    def test_error_positions_and_fail_fast(self):
        cat = classifier()
        results = cat.classify_many([ENGLISH, "", NOISE, NORWEGIAN], ranked=True,
                                    errors="return")
        self.assertEqual(results[0], cat.classify_ranked(ENGLISH))
        self.assertIsInstance(results[1], ShortException)
        self.assertIsInstance(results[2], UnknownException)
        self.assertEqual(results[3], cat.classify_ranked(NORWEGIAN))

        def documents():
            yield ENGLISH
            yield NOISE
            self.fail("read past the first failure")

        with self.assertRaisesRegex(UnknownException, r"buffers\[1\]"):
            cat.classify_many(documents())
        with self.assertRaisesRegex(ShortException, r"buffers\[0\]"):
            cat.classify_many([b""])

    def test_invalid_input_propagates(self):
        cat = classifier()

        def broken():
            yield ENGLISH
            raise RuntimeError("iterator failed")

        with self.assertRaisesRegex(RuntimeError, "iterator failed"):
            cat.classify_many(broken(), errors="return")
        with self.assertRaisesRegex(TypeError, r"buffers\[1\]"):
            cat.classify_many([ENGLISH, 17], errors="return")
        for document in (ENGLISH, ENGLISH.encode(), 42):
            with self.assertRaises(TypeError):
                cat.classify_many(document)
        with self.assertRaises(ValueError):
            cat.classify_many([], errors="skip")

    def test_reentrant_iterator(self):
        cat = classifier(enabled_languages="en--utf8")

        def documents():
            yield ENGLISH
            cat.enabled_languages = "nb--utf8"
            yield NORWEGIAN
            self.assertEqual(cat.classify_many([NORWEGIAN]), [["nb--utf8"]])
            # An in-flight batch keeps its handle alive across reinitialization.
            cat.__init__(DATA / "fpdb.conf", DATA, enabled_languages="en--utf8")
            yield NORWEGIAN

        self.assertEqual(cat.classify_many(documents()),
                         [["en--utf8"], ["nb--utf8"], ["nb--utf8"]])
        self.assertEqual(cat.enabled_languages, ["en--utf8"])
