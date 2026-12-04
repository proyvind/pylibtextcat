"""Python bindings for the libexttextcat language classifier."""
import os
import operator
import warnings

import _textcat

__version__ = "0.3.0"
TextCat_version = _textcat.version
__author__ = "Per Øyvind Karlsen"


class ShortException(Exception):
    """Input is too short for classification."""


class UnknownException(Exception):
    """No fingerprint matches the input."""


class TextCat:
    """Load a configuration and its fingerprint files."""

    def __init__(self, conffile, prefix=None):
        directory = os.fsencode(prefix) if prefix is not None else b""
        if directory and not directory.endswith(b"/"):
            directory += b"/"
        self._handle = _textcat.open(os.fsencode(conffile), directory)

    @property
    def languages(self):
        """Fingerprint names in database order."""
        return _textcat.languages(self._handle)

    def classify(self, buffer, size=0):
        """Return candidate names. Size is a UTF-8 byte limit, with zero meaning all."""
        data = buffer.encode("utf-8") if isinstance(buffer, str) else buffer
        if not isinstance(data, bytes):
            raise TypeError("buffer must be str or bytes")
        size = operator.index(size) or len(data)
        if size > len(data):
            warnings.warn("size exceeds the buffer, processing the full buffer", stacklevel=2)
            size = len(data)
        result = _textcat.classify(self._handle, data, size)
        if result == _textcat.SHORT:
            raise ShortException("Document too short for classification")
        if isinstance(result, int):
            raise UnknownException("Unable to recognize the language")
        return result
