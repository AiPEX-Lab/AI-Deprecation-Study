#!/usr/bin/env python3
"""
Supplementary Note 5: names found when formatting variants, prose names and misspellings are also searched.

Usage: python search_name_variants.py [markdown folder]
Output: results/name_variant_results.csv, one row per paper with a match. The names of each step include those of the
step before it. The ChatGPT columns count mentions in the methods, experiments and results sections.
"""
import re
import sys
from collections import Counter
from multiprocessing import Pool

import name_matching as N
from name_matching import ListMatcher, MisspellingMatcher, VariantMatcher, corpus_files, counted, file_label, prepare, read_text
from md_processor import extract_text_excluding_references  # code/ is on the path after name_matching
from search_chatgpt_by_section import parse_sections
from text_utils import normalize_text

LISTED = ListMatcher()
VARIANT = VariantMatcher()
MISSPELLED = MisspellingMatcher(VARIANT)


def section_texts(text):
    parts = parse_sections(text)
    return ["\n".join(body for _, body in parts.get(s, [])) for s in ("methods", "experiments", "results")]


def process(path):
    raw = read_text(path)
    text = extract_text_excluding_references(raw)
    names = {n for n, _, _ in LISTED.find(normalize_text(text))}
    text = prepare(text)
    formatting = names | {m[0] for m in VARIANT.find(text)}
    wrong = MISSPELLED.find(text)
    misspelled = formatting | {m[0] for m in wrong}
    with_formatting = with_misspellings = 0
    for part in section_texts(raw):
        plain = len(re.findall(r"\bchatgpt\b", part, re.I))
        part = prepare(part)
        a = sum(m[0] == "chatgpt" for m in VARIANT.find(part))
        b = a + sum(m[0] == "chatgpt" for m in MISSPELLED.find(part))
        with_formatting += max(plain, a)
        with_misspellings += max(plain, b)
    words = Counter((m[4], m[5]) for m in wrong)
    show = lambda s: ", ".join(sorted(filter(counted, s)))
    row = {"File": file_label(path), "names_with_formatting": show(formatting), "names_with_misspellings": show(misspelled),
           "chatgpt_with_formatting": with_formatting, "chatgpt_with_misspellings": with_misspellings,
           "misspelled_words": "; ".join(f"{w} -> {f}: {n}" for (w, f), n in sorted(words.items()))}
    return row if row["names_with_misspellings"] or with_misspellings or words else None


def main():
    files = corpus_files(sys.argv[1] if len(sys.argv) > 1 else N.CORPUS)
    with Pool() as pool:
        rows = [r for r in pool.imap(process, files, chunksize=20) if r]
    if not rows:
        sys.exit("No Markdown files found, or no names in them.")
    N.write_csv(N.RESULTS / "name_variant_results.csv", rows)
    print(f"{len(files):,} papers searched, {sum(bool(r['names_with_misspellings']) for r in rows):,} name a closed-source model")


if __name__ == "__main__":
    main()
