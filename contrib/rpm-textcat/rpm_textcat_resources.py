"""Read literal file requirements from XSLT, RELAX NG and native GNU ld wrappers."""
import codecs
import os
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urljoin, urlsplit
from xml.parsers import expat


XSL = "http://www.w3.org/1999/XSL/Transform"
RNG = "http://relaxng.org/ns/structure/1.0"
BASE = "http://www.w3.org/XML/1998/namespace}base"
XML_LABELS = {"xslt", "relaxng"}
RESOURCE_LABELS = XML_LABELS | {"ldscript"}
MAX_RESOURCE_BYTES = 4 * 1024 * 1024
FILE_PATH = re.compile(r"/[A-Za-z0-9_+@./~-]+")
RNG_ROOTS = set("""grammar element attribute group interleave choice optional zeroOrMore
                   oneOrMore list mixed ref parentRef empty text value data notAllowed externalRef""".split())


class UnsupportedDocument(ValueError):
    pass


def file_requirement(path):
    if (len(path) > 4095 or not FILE_PATH.fullmatch(path) or path.startswith("//") or path.endswith("/")
            or any(part in {".", ".."} for part in path.split("/"))):
        return None
    return posixpath.normpath(path)


def literal_uri(value):
    if (any(c.isspace() or ord(c) < 32 or c in "{}?#\\" for c in value)
            or re.search(r"%(?:[01][0-9a-f]|2f|5c|7f)", value, re.I)):
        return False
    uri = urlsplit(value)
    return uri.scheme != "file" or uri.path.startswith("/")


def local_reference(base, href):
    href = href.strip()
    try:
        if not href or not literal_uri(href):
            return None
        uri = urlsplit(urljoin(base, href))
        if uri.scheme != "file" or uri.netloc not in ("", "localhost") or uri.query or uri.fragment:
            return None
        return file_requirement(unquote(uri.path, errors="strict"))
    except ValueError:
        return None


def xml_references(data, installed):
    parser = expat.ParserCreate(namespace_separator="}")
    file_uri = Path(installed).as_uri()
    stack = []
    requirements = set()
    label = None

    def start(name, attrs):
        nonlocal label
        namespace, _, tag = name.rpartition("}")
        if not stack:
            if namespace == XSL and tag in {"stylesheet", "transform", "package"}:
                label = "xslt"
            elif namespace == RNG and tag in RNG_ROOTS:
                label = "relaxng"
            else:
                raise UnsupportedDocument
        if len(stack) >= 256:
            raise UnsupportedDocument
        base, active, parent = stack[-1] if stack else (file_uri, True, None)
        if active and BASE in attrs:
            try:
                active = literal_uri(attrs[BASE])
                if active:
                    base = urljoin(base, attrs[BASE])
            except ValueError:
                active = False
            if len(base) > 8192:
                raise UnsupportedDocument
        if label == "xslt":
            active = active and namespace == XSL and "use-when" not in attrs and "_use-when" not in attrs
            reference = len(stack) == 1 and tag in {"include", "import"} and "_href" not in attrs
        else:
            # Foreign elements (including their descendants) are schema annotations.
            active = active and namespace == RNG
            reference = tag == "externalRef" or (tag == "include" and parent in {"grammar", "div", "include"})
        if active and reference and "href" in attrs:
            target = local_reference(base, attrs["href"])
            if target:
                requirements.add(target)
        stack.append((base, active, tag))

    def reject_doctype(*args):
        raise UnsupportedDocument

    parser.StartDoctypeDeclHandler = reject_doctype
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: stack.pop()
    try:
        parser.Parse(data, True)
    except (expat.ExpatError, LookupError, ValueError):
        return None
    return label, requirements


LD_DIRECTIVES = {"INPUT", "GROUP", "AS_NEEDED"}
LD_METADATA = {"OUTPUT_FORMAT", "OUTPUT_ARCH", "TARGET", "SEARCH_DIR"}
LD_TOPLEVEL = LD_METADATA | (LD_DIRECTIVES - {"AS_NEEDED"})
LD_TOKEN = re.compile(r'/\*.*?\*/|\s+|"[^"\\\r\n]*"|[(),;]|(?:(?!/\*)[A-Za-z0-9_+./$:=@~-])+', re.S)
LD_START = re.compile(rb'(?:(?:GROUP|INPUT|OUTPUT_FORMAT|OUTPUT_ARCH|TARGET|SEARCH_DIR)\s*\(|INCLUDE\s+)')


def looks_like_ld(head):
    while head.startswith(b"/*"):
        end = head.find(b"*/", 2)
        if end < 0:
            return False
        head = head[end + 2:].lstrip()
    return bool(LD_START.match(head))


def ld_tokens(text):
    end = 0
    while end < len(text):
        match = LD_TOKEN.match(text, end)
        if match is None:
            raise UnsupportedDocument
        end = match.end()
        token = match[0]
        if not token.isspace() and not token.startswith("/*"):
            yield token


def ld_wrapper(tokens):
    requirements = set()
    depth = 0
    metadata = False
    has_input = False
    for token in tokens:
        if depth == 0 and token == ";":
            continue
        if depth == 0 and token == "INCLUDE":
            operand = next(tokens, None)
            if operand in {None, "(", ")", ",", ";"}:
                return None
            target = file_requirement(operand.strip('"'))
            if target:
                requirements.add(target)
            has_input = True
        elif depth == 0 or (token == "AS_NEEDED" and not metadata):
            if depth == 0 and token not in LD_TOPLEVEL:
                return None
            if next(tokens, None) != "(":
                return None
            metadata = token in LD_METADATA
            has_input |= not metadata
            depth += 1
        elif token == ")":
            depth -= 1
        elif token in {"(", ";"}:
            return None
        elif not metadata and token != ",":
            target = file_requirement(token.strip('"'))
            if target:
                requirements.add(target)
    return ("ldscript", requirements) if has_input and depth == 0 else None


def ld_references(data):
    try:
        return ld_wrapper(ld_tokens(data.decode("ascii")))
    except (UnicodeDecodeError, UnsupportedDocument):
        return None


def text_prefix(raw):
    """Normalise BOM-marked UTF-16 XML for the byte-based fingerprints."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            text = codecs.getincrementaldecoder("utf-16")().decode(raw, final=False)
        except UnicodeError:
            return raw
        if text.lstrip().startswith("<"):
            return text.encode("utf-8")
    return raw


def resource_result(fd, installed, raw, sample, label):
    """Use n-gram evidence to select a reader, with signatures for terse inputs."""
    head = sample.removeprefix(b"\xef\xbb\xbf").lstrip()
    if not head or b"\0" in sample:
        return None
    if head.startswith(b"<"):
        if label not in XML_LABELS and XSL.encode() not in sample and RNG.encode() not in sample:
            return None
        xml = True
    elif label == "ldscript" or looks_like_ld(head):
        xml = False
    else:
        return None
    size = os.fstat(fd).st_size
    if size > MAX_RESOURCE_BYTES:
        return None, set()
    data = raw if size == len(raw) else os.pread(fd, MAX_RESOURCE_BYTES + 1, 0)
    if len(data) > MAX_RESOURCE_BYTES:
        return None, set()
    result = xml_references(data, installed) if xml else ld_references(data)
    return result if result is not None else (None, set())
