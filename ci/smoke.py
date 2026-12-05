"""Exercise an installed distribution with its default database and custom training."""
import importlib.metadata
import os
from pathlib import Path
import sys
import tempfile

from textcat import TextCat, __version__, create_fingerprint

assert __version__ == importlib.metadata.version("pylibtextcat3") == sys.argv[1]
assert "TEXTCAT_DATA" not in os.environ
default = TextCat.from_default()
assert "nb--utf8" in default.languages and len(default.languages) >= 150
sample = ("Dei veit ikkje kva dei skal gjere, men dei vonar at dei kan kome heim att "
          "før det vert kveld. Me bur i ei lita bygd og høyrer til mellom fjella, "
          "der ungane våre har vakse opp.")
assert default.classify(sample) == ["nn--utf8"]
with tempfile.TemporaryDirectory() as directory:
    data = Path(directory)
    (data / "custom.lm").write_bytes(create_fingerprint(sample))
    (data / "fpdb.conf").write_text("custom.lm custom\n", encoding="ascii")
    custom = TextCat(data / "fpdb.conf", data)
    assert custom.classify_ranked(sample) == [("custom", 0)]
print(f"{__version__}, Python {sys.version.split()[0]}, {len(default.languages)} default profiles")
