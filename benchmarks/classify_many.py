"""Compare single and batch calls on the same libexttextcat ShortTexts excerpts."""
import argparse
import os
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from textcat import ShortException, TextCat, UnknownException


LANGUAGES = ("nb", "nn", "da", "sv", "en")


def classify_individually(classifier, documents):
    results = []
    for document in documents:
        try:
            result = classifier.classify(document)
        except (ShortException, UnknownException) as exc:
            result = exc
        results.append(result)
    return results


def signature(results):
    return [type(item) if isinstance(item, Exception) else item for item in results]


def measure(operation, documents):
    start = perf_counter_ns()
    for _ in range(5):
        operation()
    return (perf_counter_ns() - start) / (5 * len(documents) * 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shorttexts", type=Path, help="upstream langclass/ShortTexts directory")
    parser.add_argument("--data", type=Path,
                        default=os.environ.get("TEXTCAT_DATA", "/usr/share/libexttextcat"))
    args = parser.parse_args()
    documents = []
    for lang in LANGUAGES:
        words = (args.shorttexts / f"{lang}.txt").read_text(encoding="utf-8-sig").split()
        for offset in range(0, 300, 30):
            documents.append(" ".join(words[offset:offset + 48]).encode("utf-8"))

    classifier = TextCat(args.data / "fpdb.conf", args.data)
    for selection in (None, [f"{lang}--utf8" for lang in LANGUAGES]):
        classifier.enabled_languages = selection

        def single():
            return classify_individually(classifier, documents)

        def batch():
            return classifier.classify_many(documents, errors="return")

        if signature(single()) != signature(batch()):
            raise RuntimeError("Single and batch results differ")
        timings = {single: [], batch: []}
        for iteration in range(9):
            order = (single, batch) if iteration % 2 == 0 else (batch, single)
            for operation in order:
                timings[operation].append(measure(operation, documents))
        single_us, batch_us = median(timings[single]), median(timings[batch])
        print(f"{len(classifier.enabled_languages):3d} profiles: single {single_us:.1f} us/doc, "
              f"batch {batch_us:.1f} us/doc, single/batch {single_us / batch_us:.3f}")


if __name__ == "__main__":
    main()
