"""Build a libexttextcat profile database from one text corpus per label."""
import argparse
from pathlib import Path
import re

from textcat import create_fingerprint


def train(corpus, destination):
    samples = sorted(corpus.glob("*.txt"))
    if len(samples) < 2:
        raise ValueError("supply at least two competing profiles")
    destination.mkdir(parents=True, exist_ok=True)
    entries = []
    for sample in samples:
        label = sample.stem
        if not re.fullmatch(r"[A-Za-z0-9_-]+", label):
            raise ValueError(f"invalid profile label {label!r}")
        fingerprint = create_fingerprint(sample.read_bytes(), utf8_aware=False)
        (destination / f"{label}.lm").write_bytes(fingerprint)
        entries.append(f"{label}.lm {label}\n")
    (destination / "fpdb.conf").write_text("".join(entries), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    train(args.corpus, args.destination)
