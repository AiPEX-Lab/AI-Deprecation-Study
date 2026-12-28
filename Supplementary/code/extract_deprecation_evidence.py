#!/usr/bin/env python3
"""
For every pair of a paper and an already-deprecated model name, extract:
  - Combined_Windows  -- 50-words-before/50-words-after each occurrence
                         of the deprecated keyword in the paper, excluding
                         the references section.
  - Rich_Evidence     -- full text of the section(s) where the keyword
                         appeared, truncated to 1,500 words centered on
                         the first keyword occurrence per section.

The final labels are in census/deprecation_labels_final.csv.

Usage: python extract_deprecation_evidence.py [markdown folder]
Output: results/deprecation_pairs_to_label.csv
"""
import csv
import os
import re
import string
import sys
from multiprocessing import Pool
from pathlib import Path

from md_processor import search_keywords_in_markdown

csv.field_size_limit(sys.maxsize)

ROOT      = Path(__file__).resolve().parents[1]
MD_DIR    = ROOT / "markdown"
NAME_LIST = ROOT / "keywords" / "model_names_294.csv"
OUT_CSV   = ROOT / "results" / "deprecation_pairs_to_label.csv"

WINDOW_WORDS         = 50
MAX_WINDOWS_PER_PAIR = 8
MAX_SECTION_WORDS    = 1500


def norm(s):
    return re.sub(r'[-_\s@*.]', '', s.lower())

REFERENCE_HEADERS = [
    r'^#{1,6}\s*references?\s*$',
    r'^#{1,6}\s*bibliography\s*$',
    r'^#{1,6}\s*works?\s+cited\s*$',
]
END_REFERENCE_HEADERS = [
    r'^#{1,6}\s*appendix',
    r'^#{1,6}\s*acknowledgement',
    r'^#{1,6}\s*supplementary',
]
REF_PAT = re.compile('|'.join(REFERENCE_HEADERS), re.IGNORECASE)
END_REF_PAT = re.compile('|'.join(END_REFERENCE_HEADERS), re.IGNORECASE)

O1_O3_SUFFIXES = [
    'deepresearch', 'pro', 'mini', 'preview',
    '20250416', '20250626', '20250131', '20250610',
    '20241217', '20240912', '20250319',
]


def normalize_text(text):
    if not text:
        return ""
    text = text.translate(str.maketrans('', '', string.punctuation))
    text = text.lower()
    return re.sub(r'\s+', ' ', text).strip()


def strip_references(text):
    out = []
    in_refs = False
    for line in text.split('\n'):
        if not in_refs and REF_PAT.match(line.strip()):
            in_refs = True
            continue
        if in_refs and (END_REF_PAT.match(line.strip()) or
                         re.match(r'^#{1,2}\s+[A-Z]', line.strip())):
            in_refs = False
        if not in_refs:
            out.append(line)
    return '\n'.join(out)


def parse_sections(text):
    sections = []
    current_heading = ''
    current_content = []
    for line in text.split('\n'):
        m = re.match(r'^(#{1,3})\s+(.+)$', line)
        if m:
            if current_content:
                sections.append((current_heading, '\n'.join(current_content)))
            current_heading = m.group(2).strip()
            current_content = []
        else:
            current_content.append(line)
    if current_content:
        sections.append((current_heading, '\n'.join(current_content)))
    return sections


def get_pattern(keyword):
    n = norm(keyword)
    if n == 'o1':
        return r'\bo1(?:' + '|'.join(O1_O3_SUFFIXES) + r')\b'
    if n == 'o3':
        return r'\bo3(?:' + '|'.join(O1_O3_SUFFIXES) + r')\b'
    return r'\b' + re.escape(n) + r'\b'


def keyword_centered_truncate(text, keyword, max_words):
    words = text.split()
    if len(words) <= max_words:
        return text
    kw = norm(keyword)
    for i, w in enumerate(words):
        if kw in re.sub(r'[^a-z0-9]', '', w.lower()):
            half = max_words // 2
            start = max(0, i - half)
            end = min(len(words), start + max_words)
            return ' '.join(words[start:end])
    return ' '.join(words[:max_words])


def get_title(text):
    for line in text.split('\n'):
        m = re.match(r'^#{1,2}\s+(.+)$', line)
        if m:
            return m.group(1).strip()[:120]
    return ""


def process_paper(md_path, keyword):
    """Return (title, combined_windows, sections_hit, rich_evidence, window_count)."""
    if not os.path.exists(md_path):
        return ('', '', '', '', 0)
    try:
        with open(md_path, 'r', encoding='utf-8') as f:
            text = f.read()
    except Exception:
        return ('', '', '', '', 0)

    title = get_title(text)
    text = strip_references(text)
    sections = parse_sections(text)

    pat = get_pattern(keyword)
    sections_with_hits = []   # list of (heading, full_section_content, [windows])
    for heading, content in sections:
        norm_text = normalize_text(content)
        words = norm_text.split()
        windows = []
        for m in re.finditer(pat, norm_text):
            wi = len(norm_text[:m.start()].split())
            start = max(0, wi - WINDOW_WORDS)
            end = min(len(words), wi + WINDOW_WORDS + 1)
            windows.append(' '.join(words[start:end]))
        if windows:
            sections_with_hits.append((heading.strip(), content, windows))

    if not sections_with_hits:
        return (title, '', '', '', 0)

    # Combined windows
    win_blocks = []
    n_windows = 0
    sections_hit = []
    for heading, _, windows in sections_with_hits:
        sections_hit.append(heading)
        for w in windows:
            n_windows += 1
            if n_windows > MAX_WINDOWS_PER_PAIR:
                break
            win_blocks.append(f"[Window {n_windows}] section: {heading}\n  {w}")
        if n_windows > MAX_WINDOWS_PER_PAIR:
            break

    combined = '\n\n'.join(win_blocks)
    sections_hit_str = ' | '.join(sections_hit)

    # Rich evidence: full sections, truncated to 1500 words centered on keyword
    rich_blocks = []
    for heading, content, _ in sections_with_hits:
        truncated = keyword_centered_truncate(content.strip(), keyword, MAX_SECTION_WORDS)
        rich_blocks.append(f"[Section: {heading}]\n{truncated}")
    rich = '\n\n'.join(rich_blocks)

    return (title, combined, sections_hit_str, rich, n_windows)


def deprecated_pairs(md_path):
    """One row for each already-deprecated name in the paper."""
    found = search_keywords_in_markdown(md_path, DEPRECATED)['matches']
    folder = Path(md_path).parent.name
    m = re.match(r'(aaai|iclr|icml|neurips)_(\d{4})', folder + '_', re.IGNORECASE) or \
        re.match(r'(aaai|iclr|icml|neurips)_?(\d{4})', Path(md_path).stem, re.IGNORECASE)
    rows = []
    for name in (match['keyword'] for match in found):
        title, combined, sections_hit, rich, n_win = process_paper(md_path, name)
        rows.append({
            'File': f"{folder}/{Path(md_path).stem}", 'Paper_Title': title,
            'Year': m.group(2) if m else '', 'Venue': m.group(1).lower() if m else '',
            'Deprecated_Keyword': name, 'Sections_Hit': sections_hit, 'Window_Count': n_win,
            'Combined_Windows': combined, 'Rich_Evidence': rich, 'Label': '', 'Reasoning': '',
        })
    return rows


with open(NAME_LIST, encoding='utf-8') as f:
    DEPRECATED = [r['normalized_name'] for r in csv.DictReader(f) if r['shut_down_by_2026_02_13'] == 'yes']


def main():
    md_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else MD_DIR
    files = sorted(str(p) for p in md_dir.rglob('*.md'))
    with Pool() as pool:
        all_rows = [r for rows in pool.imap(deprecated_pairs, files, chunksize=20) for r in rows]
    if not all_rows:
        sys.exit(f"No Markdown files with deprecated names found in {md_dir}")

    # Stable sort
    all_rows.sort(key=lambda x: (x['Year'], x['Venue'], x['Deprecated_Keyword'],
                                  x['File']))
    OUT_CSV.parent.mkdir(exist_ok=True)
    with open(OUT_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"Wrote {OUT_CSV}")
    print(f"  Total pairs: {len(all_rows)} in {len({r['File'] for r in all_rows})} papers")


if __name__ == '__main__':
    main()
