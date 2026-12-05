"""Check the inferred file against the program that consumes each format."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from lxml import etree
from textcat import TextCat

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from rpm_textcat import file_requires


def verify(classifier, source, target, consume, expected_failure):
    frame = b";" + os.fsencode(source) + b"\n" + os.fsencode(target) + b"\n"
    assert file_requires(classifier, [os.fsencode(source)], "/") == frame
    consume()
    target.rename(target.with_name(target.name + ".saved"))
    try:
        consume()
    except expected_failure:
        return
    raise AssertionError(f"{source.name} still loaded without {target.name}")


def main():
    profiles = HERE.parent / "build/textcat-profiles"
    cat = TextCat(profiles / "fpdb.conf", profiles, utf8_aware=False)
    parser = etree.XMLParser(no_network=True, resolve_entities=False)
    with TemporaryDirectory() as work:
        root = Path(work)
        style, layout = root / "style", root / "layout.xsl"
        style.write_text('<x:stylesheet xmlns:x="http://www.w3.org/1999/XSL/Transform" version="1.0"><x:import href="layout.xsl"/></x:stylesheet>')
        layout.write_text('<x:stylesheet xmlns:x="http://www.w3.org/1999/XSL/Transform" version="1.0"><x:template match="/"><loaded/></x:template></x:stylesheet>')

        def transform():
            xslt = etree.XSLT(etree.parse(str(style), parser),
                              access_control=etree.XSLTAccessControl(read_network=False, write_network=False))
            assert xslt(etree.fromstring(b"<doc/>")).getroot().tag == "loaded"

        verify(cat, style, layout, transform, etree.XSLTParseError)

        schema, leaf = root / "schema", root / "leaf.rng"
        schema.write_text('<externalRef xmlns="http://relaxng.org/ns/structure/1.0" href="leaf.rng"/>')
        leaf.write_text('<element xmlns="http://relaxng.org/ns/structure/1.0" name="accepted"><empty/></element>')

        def validate():
            rng = etree.RelaxNG(etree.parse(str(schema), parser))
            assert rng.validate(etree.fromstring(b"<accepted/>"))

        verify(cat, schema, leaf, validate, etree.RelaxNGParseError)

        wrapper, obj = root / "linker-input", root / "part.o"
        subprocess.run(["as", "-o", str(obj)], input=b".data\n.byte 7\n", check=True)
        wrapper.write_text(f"INPUT ( {obj} )\n")

        def link():
            result = subprocess.run(["ld", "-r", "-T", str(wrapper), "-o", str(root / "merged.o")],
                                    capture_output=True)
            if result.returncode:
                if not obj.exists():
                    assert os.fsencode(obj) in result.stderr, result.stderr
                result.check_returncode()

        verify(cat, wrapper, obj, link, subprocess.CalledProcessError)
    print("libxslt, libxml2/RELAX NG and GNU ld each used the reported input and failed when it was removed.")


if __name__ == "__main__":
    main()
