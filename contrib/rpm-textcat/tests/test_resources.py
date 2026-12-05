import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from textcat import TextCat
import rpm_textcat as cli
from rpm_textcat_resources import MAX_RESOURCE_BYTES, RNG, XSL, ld_references, xml_references
from train import train


HERE = Path(__file__).resolve().parent
NAME = "/usr/share/work/main"


class ReferenceTests(unittest.TestCase):
    def test_stylesheet_namespace_parent_and_base(self):
        doc = f'''<s:package xmlns:s="{XSL}" xml:base="../shared/">
            <s:include href="types.xsl"/><s:import xml:base="more/" href="../base.xsl"/>
            <s:template match="/"><s:include href="nested.xsl"/></s:template>
            <include href="foreign.xsl"/><s:include href="conditional" use-when="false()"/>
            <s:include href="shadow" _href="{{'dynamic'}}"/></s:package>'''
        self.assertEqual(xml_references(doc.encode(), NAME),
                         ("xslt", {"/usr/share/shared/types.xsl", "/usr/share/shared/base.xsl"}))

    def test_rng_externalref_in_a_pattern_and_annotations(self):
        doc = f'''<choice xmlns="{RNG}" xml:base="pieces/">
            <externalRef href="valid.rng"/><empty/>
            <doc xmlns="urn:example"><externalRef xmlns="{RNG}" href="annotation.rng"/></doc>
            </choice>'''
        self.assertEqual(xml_references(doc.encode(), NAME), ("relaxng", {"/usr/share/work/pieces/valid.rng"}))
        self.assertEqual(xml_references(f'<externalRef xmlns="{RNG}" href="short"/>'.encode(), NAME),
                         ("relaxng", {"/usr/share/work/short"}))

    def test_ignore_nonlocal_or_ambiguous_references(self):
        hrefs = ["https://example.org/schema", "//example.org/remote", "data:text/plain,x",
                 "file://example.org/remote", "#self", "a?x", "bad%20name", "%0Aother", "dir/",
                 "other%2Ffile", "file:relative", "bad&#10;name"]
        parts = ''.join(f'<s:include href="{h}"/>' for h in hrefs)
        doc = f'<s:stylesheet xmlns:s="{XSL}">{parts}<s:include href="file:///opt/local.xsl"/></s:stylesheet>'
        self.assertEqual(xml_references(doc.encode(), NAME), ("xslt", {"/opt/local.xsl"}))
        remote = f'<s:transform xmlns:s="{XSL}" xml:base="https://example.org/"><s:include href="/a"/></s:transform>'
        self.assertEqual(xml_references(remote.encode(), NAME), ("xslt", set()))

    def test_malformed_and_dtd_documents_do_not_return_partial_results(self):
        start = f'<s:stylesheet xmlns:s="{XSL}"><s:include href="/a"/>'
        self.assertIsNone(xml_references(start.encode(), NAME))
        self.assertIsNone(xml_references(('<!DOCTYPE stylesheet SYSTEM "catalog.dtd">' + start + '</s:stylesheet>').encode(), NAME))
        self.assertIsNone(xml_references(b'<guide><include href="/a"/></guide>', NAME))

    def test_ambiguous_xml_base_only_skips_affected_references(self):
        bases = ['fake&#10;name/', 'file:relative/', 'ambiguous%2Fdirectory/', 'http://[broken']
        includes = ''.join(f'<s:include xml:base="{b}" href="leaf.xsl"/>' for b in bases)
        doc = f'<s:stylesheet xmlns:s="{XSL}">{includes}<s:include href="good.xsl"/></s:stylesheet>'
        self.assertEqual(xml_references(doc.encode(), NAME), ("xslt", {"/usr/share/work/good.xsl"}))

    def test_native_linker_operands(self):
        doc = b'''OUTPUT_FORMAT("elf") /* INPUT(/not/used) */
                 INPUT ( "/usr/lib/start.o", local.o -lfoo )
                 GROUP (/usr/lib/core.a AS_NEEDED(/usr/lib/late.so)) ;
                 INCLUDE /usr/share/ld/map.ld'''
        self.assertEqual(ld_references(doc), ("ldscript", {"/usr/lib/start.o", "/usr/lib/core.a",
                                                            "/usr/lib/late.so", "/usr/share/ld/map.ld"}))
        self.assertEqual(ld_references(b'INPUT(-lc =/relative/sysroot $SYSROOT/target.o)'), ("ldscript", set()))

    def test_linker_requires_a_complete_supported_wrapper(self):
        for doc in [b'/* GROUP(/lib/file) */', b'GROUP(/lib/one) invalid', b'INPUT(/path',
                    b'GROUP(/lib/one) SECTIONS { .text : { *(.text) } }', b'The manual says INPUT(/usr/test)',
                    b'LIB(/opt/file)', b'AS_NEEDED(/opt/file)']:
            self.assertIsNone(ld_references(doc), doc)


class ResourceGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        db = cls.root / "profiles"
        train(HERE.parent / "corpus", db)
        cls.classifier = TextCat(db / "fpdb.conf", db, utf8_aware=False)

    def test_multifile_and_subpackage_ownership(self):
        a = self.root / "view with spaces"
        b = self.root / "part"
        a.write_text(f'<t:transform xmlns:t="{XSL}"><t:import href="part"/><t:include href="other"/></t:transform>')
        b.write_text(f'<t:transform xmlns:t="{XSL}"/>')
        path, part = map(os.fsencode, (a, b))
        self.assertEqual(cli.file_requires(self.classifier, [path, part], self.root), b";" + path + b"\n/other\n")
        # A target present in the buildroot can belong to a different binary RPM.
        self.assertEqual(cli.file_requires(self.classifier, [path], self.root), b";" + path + b"\n/other\n/part\n")

    def test_thin_inputs_binary_oversize_and_symlink(self):
        path = self.root / "tiny wrapper"
        path.write_bytes(b'INPUT(/opt/start.o)')
        encoded = os.fsencode(path)
        self.assertEqual(cli.file_requires(self.classifier, [encoded], self.root), b";" + encoded + b"\n/opt/start.o\n")
        path.write_bytes(b'INPUT(/opt/start.o)\0binary')
        self.assertFalse(cli.file_requires(self.classifier, [encoded], self.root))
        path.write_bytes(b'INPUT(/opt/start.o)\n' + b' ' * MAX_RESOURCE_BYTES)
        self.assertFalse(cli.file_requires(self.classifier, [encoded], self.root))
        alias = self.root / "alias"
        alias.symlink_to(path)
        self.assertFalse(cli.file_requires(self.classifier, [os.fsencode(alias)], self.root))

    def test_path_must_be_inside_buildroot(self):
        with self.assertRaises(ValueError):
            cli.file_requires(self.classifier, [b"/outside"], self.root)
        with self.assertRaises(ValueError):
            cli.file_requires(self.classifier, [], None)

    def test_bom_marked_xml_on_both_byte_orders(self):
        path = self.root / "utf16"
        xml = f'<s:stylesheet xmlns:s="{XSL}"><s:include href="/utf/layout"/></s:stylesheet>'
        for encoding, bom in [("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")]:
            path.write_bytes(bom + xml.encode(encoding))
            with path.open("rb") as stream:
                result = cli.inspect_file(self.classifier, stream.fileno(), NAME)
                self.assertEqual(result, ("xslt", {"/utf/layout"}))
