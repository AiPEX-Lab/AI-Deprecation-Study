#!/usr/bin/env python3
"""
Supplementary Note 5: how many inserted misspellings are found. One random error (insertion, deletion, substitution or a
swap of neighboring letters) is put into the family word of one mention in each of 1,000 papers. The error counts as
found if the search still returns the same name at that place.

Two kinds of error are outside the rule by design: errors in the first letter, and errors in 3-letter families (GPT)
other than swaps.

Needs the same package and word list as build_misspelling_map.py. The sample depends on the seed and on the order of the
files. To repeat the sample in inserted_misspellings.csv, pass a text file that lists the Markdown files in the order
of the rows of ../data/paper_text_search_results.csv.

Usage: python insert_misspellings.py [markdown folder or file list]
Output: results/inserted_misspellings.csv
"""
import random
import re
import string
import sys

import name_matching as N
from build_misspelling_map import FAMILIES, misspelled_family
from name_matching import MisspellingMatcher, VariantMatcher, corpus_files, counted, file_label, prepare, read_text
from md_processor import extract_text_excluding_references  # code/ is on the path after name_matching

SEED, PAPERS = 20261222, 1000
ERRORS = ("insertion", "deletion", "substitution", "transposition")


def change(word, error, rng):
    """(changed word, position), or (word, -1) if no change is possible."""
    for _ in range(100):
        if error == "insertion":
            i = rng.randrange(len(word) + 1)
            c = rng.choice(string.ascii_lowercase)
            new = word[:i] + (c.upper() if word.isupper() else c) + word[i:]
        elif error == "deletion":
            i = rng.randrange(len(word))
            new = word[:i] + word[i + 1:]
        elif error == "substitution":
            i = rng.randrange(len(word))
            c = rng.choice([x for x in string.ascii_lowercase if x != word[i].lower()])
            new = word[:i] + (c.upper() if word[i].isupper() else c) + word[i + 1:]
        else:
            i = rng.randrange(len(word) - 1)
            if word[i].lower() == word[i + 1].lower():
                continue
            new = word[:i] + word[i + 1] + word[i] + word[i + 2:]
        if new and new.lower() != word.lower():
            return new, i
    return word, -1


def main():
    searched = N.RESULTS / "name_variant_results.csv"
    if not searched.exists():
        sys.exit("Run search_name_variants.py first.")
    # papers that name a counted model once formatting variants are included
    named = {r["File"] for r in N.read_csv(searched) if r["names_with_formatting"]}
    files = [f for f in corpus_files(sys.argv[1] if len(sys.argv) > 1 else N.CORPUS) if file_label(f) in named]
    rng = random.Random(SEED)
    variants = VariantMatcher()
    misspellings = MisspellingMatcher(variants, misspelled_family)
    rng.shuffle(files)
    rows = []
    for path in files:
        if len(rows) >= PAPERS:
            break
        text = prepare(extract_text_excluding_references(read_text(path)))
        mentions = [(name, s + w.start(), s + w.end(), w.group(0).lower()) for name, s, _, found in variants.find(text) if counted(name)
                    for w in re.finditer(r"[A-Za-z]+", found) if w.group(0).lower() in FAMILIES]
        if not mentions:
            continue
        name, start, end, family = rng.choice(mentions)
        error = rng.choice(ERRORS)
        new, position = change(text[start:end], error, rng)
        if position < 0:
            continue
        left = max(0, start - 120)
        window = text[left:start] + new + text[end:end + 120]
        s, e = start - left, start - left + len(new)
        found = any(m[0] == name and m[1] <= s and m[2] >= e for m in [*variants.find(window), *misspellings.find(window)])
        outside = "first letter" if position == 0 else "three letter non transposition" if len(family) <= 3 and error != "transposition" else ""
        rows.append({"File": file_label(path), "name": name, "family": family, "error_type": error, "original_word": text[start:end],
                     "changed_word": new, "position": position, "outside_the_rule": outside, "recovered": int(found)})
    N.write_csv(N.RESULTS / "inserted_misspellings.csv", rows)
    print(f"{len(rows):,} errors inserted, {sum(r['recovered'] for r in rows):,} found")


if __name__ == "__main__":
    main()
