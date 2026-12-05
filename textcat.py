"""Python bindings for the libexttextcat language classifier."""
from itertools import compress
import os
from pathlib import Path
import sys

import _textcat

__version__ = "1.0.0rc1"
TextCat_version = _textcat.version
__author__ = "Per Øyvind Karlsen"


class ShortException(Exception):
    """Input is too short for classification."""


class UnknownException(Exception):
    """No fingerprint matches the input unambiguously."""


def _classification_error(status, index=None):
    if status == _textcat.SHORT:
        error = ShortException
        message = "Document too short for classification"
    else:
        error = UnknownException
        message = "Unable to recognize the language"
    if index is not None:
        message = f"buffers[{index}]: {message}"
    return error(message)


def _raise_error(status, index):
    raise _classification_error(status, index)


def _checked(result):
    if isinstance(result, int):
        raise _classification_error(result)
    return result


def create_fingerprint(text: str | bytes, *, max_ngrams: int = _textcat.MAX_NGRAMS,
                       min_document_size: int = _textcat.MIN_DOCUMENT_SIZE,
                       utf8_aware: bool = True) -> bytes:
    """Train a libexttextcat .lm profile and return its ranked n-grams as bytes.

    Supply representative text in the encoding used for classification.
    Python strings use UTF-8. Set utf8_aware=False for byte-based profiles.
    ShortException signals insufficient input for min_document_size.
    """
    return _checked(_textcat.create_fingerprint(text, max_ngrams, min_document_size,
                                                utf8_aware))


def _select_languages(handle, selection):
    names = _textcat.languages(handle)
    if selection is None:
        mask = b"\x01" * len(names)
    else:
        if isinstance(selection, str):
            selection = (selection,)
        elif isinstance(selection, (bytes, bytearray)):
            raise TypeError("expected fingerprint names as str")
        selected = frozenset(selection)
        if any(not isinstance(name, str) for name in selected):
            raise TypeError("expected fingerprint names as str")
        unknown = selected.difference(names)
        if unknown:
            raise ValueError("unknown fingerprint names: " + ", ".join(sorted(unknown)))
        mask = bytes(name in selected for name in names)
    _textcat.set_enabled_mask(handle, mask)


class TextCat:
    """Load a configuration and its fingerprints, optionally restricting the search."""

    @classmethod
    def from_default(cls, **options):
        """Load TEXTCAT_DATA, packaged profiles, or the system profile database."""
        override = os.environ.get("TEXTCAT_DATA")
        if override is not None:
            directory = Path(override)
            return cls(directory / "fpdb.conf", directory, **options)
        locations = [Path(__file__).resolve().with_name("_pylibtextcat_data")]
        if _textcat.system_data:
            locations.append(Path(_textcat.system_data))
        locations.extend(Path(prefix) / "share" / "libexttextcat"
                         for prefix in (sys.prefix, "/usr/local", "/usr"))
        for directory in dict.fromkeys(locations):
            config = directory / "fpdb.conf"
            if config.is_file():
                return cls(config, directory, **options)
        raise FileNotFoundError("No libexttextcat profile database found. "
                                "Set TEXTCAT_DATA to the directory containing fpdb.conf.")

    def __init__(self, conffile, prefix=None, *, enabled_languages=None,
                 min_document_size=None, utf8_aware=True):
        directory = os.fsencode(prefix) if prefix is not None else b""
        if directory and not directory.endswith(b"/"):
            directory += b"/"
        handle = _textcat.open(os.fsencode(conffile), directory)
        if min_document_size is not None:
            _textcat.minimum_size(handle, min_document_size)
        if utf8_aware is not True:
            _textcat.utf8_aware(handle, utf8_aware)
        if enabled_languages is not None:
            _select_languages(handle, enabled_languages)
        self._handle = handle

    @property
    def languages(self):
        """All fingerprint names in database order."""
        return _textcat.languages(self._handle)

    @property
    def enabled_languages(self):
        """Active fingerprint names in database order. Assign None to enable all."""
        handle = self._handle
        return list(compress(_textcat.languages(handle), _textcat.enabled_mask(handle)))

    @enabled_languages.setter
    def enabled_languages(self, selection):
        _select_languages(self._handle, selection)

    @property
    def min_document_size(self):
        """Minimum input size required by the native fingerprint builder, in bytes."""
        return _textcat.minimum_size(self._handle)

    @min_document_size.setter
    def min_document_size(self, size):
        _textcat.minimum_size(self._handle, size)

    @property
    def utf8_aware(self):
        """Count n-grams in UTF-8 characters (True) or in raw bytes (False)."""
        return _textcat.utf8_aware(self._handle)

    @utf8_aware.setter
    def utf8_aware(self, enabled):
        _textcat.utf8_aware(self._handle, enabled)

    def classify(self, buffer, size=0):
        """Return candidate names. Size is a byte limit, with zero meaning all."""
        return _checked(_textcat.classify(self._handle, buffer, size, False))

    def classify_ranked(self, buffer, size=0):
        """Return (name, distance) pairs in order of increasing fingerprint distance."""
        return _checked(_textcat.classify(self._handle, buffer, size, True))

    def classify_many(self, buffers, *, ranked=False, errors="raise"):
        """Classify an iterable of str or bytes, returning one result per document.

        Use ranked=True for (name, distance) pairs. With errors="return",
        short and unknown documents yield exception instances in their original
        positions. Input and iterator errors always propagate.
        """
        if errors == "raise":
            failure = _raise_error
        elif errors == "return":
            failure = _classification_error
        else:
            raise ValueError("errors must be 'raise' or 'return'")
        return _textcat.classify_many(self._handle, buffers, ranked, failure)
