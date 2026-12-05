"""Verify that the package index serves exactly the tested distributions."""
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

index, version, directory = sys.argv[1:]
expected = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(directory).iterdir() if p.is_file()}
if len(expected) != 19:
    raise SystemExit(f"Expected 18 wheels and one sdist, found {len(expected)} files")
url = f"https://{index}/pypi/pylibtextcat3/{version}/json"
for attempt in range(24):
    try:
        with urlopen(url, timeout=20) as response:
            files = json.load(response)["urls"]
    except HTTPError as exc:
        if exc.code not in {404, 429, 502, 503, 504}:
            raise
        files = []
    published = {f["filename"]: f["digests"]["sha256"] for f in files}
    if any(name not in expected or expected[name] != digest for name, digest in published.items()):
        raise SystemExit(f"Published files differ from tested artifacts at {url}")
    if published == expected:
        print(f"Verified all {len(expected)} SHA-256 digests at {url}")
        break
    if attempt < 23:
        time.sleep(5)
else:
    raise SystemExit(f"Missing distributions at {url}: {sorted(expected.keys() - published.keys())}")
