#!/usr/bin/env python3
"""
Supplementary Note 5: the list of misspelled family words found in the corpus (misspelling_map.json).

Rules, using the Damerau-Levenshtein distance:
  - only family words are allowed to be misspelled, never version strings;
  - 3-letter families: one swap of neighboring letters; 4 to 7 letters: distance 1; 8 or more letters: distance 2;
  - the first letter must be correct;
  - a word is not a misspelling if it is an English word or name (with or without a final s or es), part of a searched
    name, one of the real words in NOT_MISSPELLINGS, or close to two families.

Needs the package rapidfuzz and the word list /usr/share/dict/american-english (Debian/Ubuntu package wamerican).

Usage: python build_misspelling_map.py [markdown folder]
Output: results/misspelling_map.json
"""
import json
import re
import sys
from collections import Counter
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

from rapidfuzz.distance import DamerauLevenshtein

import name_matching as N
from name_matching import VARIANTS, corpus_files, prepare, read_text

FAMILIES = ["gpt", "chatgpt", "claude", "gemini", "davinci", "curie", "babbage", "sonnet", "opus", "haiku", "turbo",
            "instant", "bison", "gecko"]
NOT_MISSPELLINGS = {"clade", "clades", "claudel", "claudet", "claudes", "haixu", "haiyu", "haisu", "haikou", "boson",
                    "biron", "bisson", "biton", "gecco", "geco", "cutie", "curi", "currie", "curien", "curiel",
                    "synnet", "songnet", "instantx", "instana"}
DICTIONARY = Path("/usr/share/dict/american-english")
WORD = re.compile(r"[A-Za-z]+")


@lru_cache(maxsize=None)
def near_families(word):
    hits = []
    for f in FAMILIES:
        if word == f or abs(len(word) - len(f)) > 2 or word[0] != f[0]:
            continue
        distance = DamerauLevenshtein.distance(word, f)
        if len(f) <= 3:
            if len(word) == 3 and distance == 1 and sorted(word) == sorted(f):
                hits.append(f)
        elif distance <= (1 if len(f) <= 7 else 2):
            hits.append(f)
    return hits


@lru_cache
def real_words():
    words = {w.strip().lower() for w in open(DICTIONARY, encoding="utf-8", errors="ignore")}
    parts = {p.lower() for r in N.read_csv(VARIANTS) for p in WORD.findall(r["written_form"])}
    return words, parts | NOT_MISSPELLINGS


@lru_cache(maxsize=None)
def misspelled_family(word):
    """The family a word is a misspelling of, or None."""
    word = word.lower()
    hits = near_families(word)
    if len(hits) != 1:
        return None
    english, other = real_words()
    if word in english or (word.endswith("s") and word[:-1] in english) or (word.endswith("es") and word[:-2] in english) or word in other:
        return None
    return hits[0]


def count(path):
    return Counter(w for w in (m.group(0).lower() for m in WORD.finditer(prepare(read_text(path)))) if near_families(w))


def main():
    files, total = corpus_files(sys.argv[1] if len(sys.argv) > 1 else N.CORPUS), Counter()
    if not files:
        sys.exit("No Markdown files found.")
    with Pool() as pool:
        for c in pool.imap_unordered(count, files, chunksize=50):
            total.update(c)
    kept = {w: misspelled_family(w) for w, _ in total.most_common() if misspelled_family(w)}
    N.RESULTS.mkdir(exist_ok=True)
    (N.RESULTS / "misspelling_map.json").write_text(json.dumps(
        {"cutoffs": {"len<=3": "adjacent transposition only", "4-7": 1, ">=8": 2}, "families": FAMILIES, "map": kept}, indent=1))
    print(f"{len(total):,} candidate words, {len(kept):,} kept")


if __name__ == "__main__":
    main()
