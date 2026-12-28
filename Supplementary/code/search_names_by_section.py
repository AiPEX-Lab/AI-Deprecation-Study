#!/usr/bin/env python3
"""
Model names in the methods, experiments and results sections of each paper (references excluded).
Uses the same matching as search_md_files.py and the same sections as search_chatgpt_by_section.py.

Usage: python search_names_by_section.py [markdown folder]
Output: results/paper_names_by_section.csv, one row per paper that names a counted model anywhere outside its references.
"""
import csv
import re
import sys
from multiprocessing import Pool
from pathlib import Path

from md_processor import extract_text_excluding_references, is_compound_model_match
from search_chatgpt_by_section import parse_sections
from text_utils import normalize_text

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ('methods', 'experiments', 'results')
O1_O3_SUFFIXES = ['deepresearch', 'pro', 'mini', 'preview', '20250416', '20250626', '20250131', '20250610',
                  '20241217', '20240912', '20250319']
COMPOUND_CHECK_KEYWORDS = {'gpt4', 'gpt3', 'gpt35', 'gpt'}

PATTERNS = {}  # normalized name -> (name, pattern)
with open(ROOT / 'keywords' / 'model_names_294.csv', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['class'] != 'generic':
            key = normalize_text(row['name'])
            suffix = '(?:' + '|'.join(O1_O3_SUFFIXES) + ')' if key in ('o1', 'o3') else ''
            PATTERNS[key] = (row['name'], re.compile(r'\b' + re.escape(key) + suffix + r'\b'))


def names_in(text):
    """Listed names in a text, in the order of the name list."""
    text = normalize_text(text)
    return [name for key, (name, pattern) in PATTERNS.items() if key in text and any(
        not (key in COMPOUND_CHECK_KEYWORDS and is_compound_model_match(key, text, m.start())) for m in pattern.finditer(text))]


def search_paper(md_path):
    with open(md_path, encoding='utf-8', errors='ignore') as f:
        text = extract_text_excluding_references(f.read())
    if not names_in(text):
        return None
    sections = parse_sections(text)
    row = {'File': f"{Path(md_path).parent.name}/{Path(md_path).stem}"}
    for s in SECTIONS:
        row[f'{s}_names'] = ', '.join(names_in('\n'.join(content for _, content in sections.get(s, []))))
    return row


def main():
    md_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'markdown'
    files = sorted(str(p) for p in md_dir.rglob('*.md'))
    with Pool() as pool:
        rows = [r for r in pool.imap(search_paper, files, chunksize=20) if r]
    if not rows:
        sys.exit(f"No Markdown files with model names found in {md_dir}")
    out = ROOT / 'results' / 'paper_names_by_section.csv'
    out.parent.mkdir(exist_ok=True)
    with open(out, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(files):,} papers searched, {len(rows):,} name a closed-source model")


if __name__ == '__main__':
    main()
