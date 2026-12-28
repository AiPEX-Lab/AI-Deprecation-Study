"""
Matchers and helpers for Supplementary Note 5. Each step keeps everything the step before it found.

ListMatcher        the main search: punctuation removed, whole words, one pattern per listed name
VariantMatcher     adds formatting variants (Unicode dashes, spaces, line breaks) and prose names such as "Claude 3 Opus"
MisspellingMatcher adds misspelled family words such as "GPT-4 Trubo"
"""
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "code"))
from md_processor import is_compound_model_match  # noqa: E402
from text_utils import normalize_text  # noqa: E402

csv.field_size_limit(sys.maxsize)
DATA, RESULTS = ROOT / "data", ROOT / "results"
CORPUS = ROOT / "markdown"  # not included
YEARS = ("2022", "2023", "2024", "2025")


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


ROWS = read_csv(ROOT / "keywords" / "model_names_294.csv")

O1_O3_SUFFIXES = ["deepresearch", "pro", "mini", "preview", "20250416", "20250626", "20250131", "20250610",
                  "20241217", "20240912", "20250319"]
COMPOUND_CHECK = {"gpt4", "gpt3", "gpt35", "gpt"}
SEARCHED = [r["name"] for r in ROWS]
GENERIC = {r["name"] for r in ROWS if r["class"] == "generic"}
VARIANTS = HERE / "formatting_variants.csv"
MISSPELLINGS = HERE / "misspelling_map.json"


def counted(name):
    return name not in GENERIC


def read_text(path):
    return Path(path).read_text(encoding="utf-8", errors="ignore")


def corpus_files(folder):
    """Markdown files of a corpus folder, or the paths in a text file with one path per line."""
    p = Path(folder)
    return [ln for ln in p.read_text().splitlines() if ln] if p.is_file() else sorted(str(f) for f in p.rglob("*.md"))


def file_label(path):
    p = Path(path)
    return f"{p.parent.name}/{p.stem}"


# ---------------------------------------------------------------- main search
class ListMatcher:
    def __init__(self, names=SEARCHED):
        self.names, self.patterns = {}, {}
        for n in names:
            self.names.setdefault(normalize_text(n), n)
        for k in self.names:
            tail = "(?:" + "|".join(O1_O3_SUFFIXES) + ")" if k in ("o1", "o3") else ""
            self.patterns[k] = re.compile(r"\b" + re.escape(k) + tail + r"\b")

    def find(self, normalized_text):
        """[(name, start, end)] in normalized text."""
        return [(self.names[k], m.start(), m.end()) for k, p in self.patterns.items() if k in normalized_text for m in p.finditer(normalized_text)
                if not (k in COMPOUND_CHECK and is_compound_model_match(k, normalized_text, m.start()))]


# ---------------------------------------------------------------- formatting variants and prose names
DASHES = {chr(c): "-" for c in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2212, 0xFE58, 0xFE63, 0xFF0D)}
DROP = {chr(c) for c in (0x00AD, 0x200B, 0x200C, 0x200D, 0xFEFF)}  # soft hyphen and zero-width characters
SEPARATOR = r"(?:[ \t\r\n_]*-[ \t\r\n_]*|[ \t\r\n_]+|\.(?=\d)|)"
COMPOUND_LEFT = re.compile(r"(?:mini|instruct|visual|video|code|bio|open|nano|co|chat|auto|med|tiny|distil)-?$", re.I)


def prepare(text):
    """Unicode dashes become '-', soft hyphens and zero-width characters are removed, other characters are NFKC-normalized."""
    out = []
    for c in text:
        if c in DROP:
            continue
        c = DASHES.get(c, c)
        if ord(c) > 127:
            c = "".join(DASHES.get(x, x) for x in unicodedata.normalize("NFKC", c))
        out.append(c)
    return "".join(out)


def written_form_pattern(form):
    return SEPARATOR.join(re.escape(p).replace(r"\.", r"\.?") for p in form.split("-") if p)


def ends_word(text, end):
    return end >= len(text) or not text[end].isalnum()


class VariantMatcher:
    def __init__(self):
        self.targets = {r["written_form"]: r["name"] for r in read_csv(VARIANTS)}
        for bare in ("o1", "o3"):  # bare o1 and o3 are often mathematical notation
            self.targets.pop(bare, None)
        groups = {}
        for form in self.targets:
            first = re.split(r"[-.]", form)[0]
            m = re.match(r"[a-z]+|\d+", first)
            groups.setdefault(m.group(0) if m else first, []).append(form)
        self.groups = {}
        for first, forms in groups.items():
            forms.sort(key=lambda x: (-len(x), x))
            any_form = "|".join(f"(?P<g{i}>{written_form_pattern(f)})" for i, f in enumerate(forms))
            self.groups[first] = (re.compile(any_form, re.I), forms)
        self.single = {f: re.compile(written_form_pattern(f), re.I) for f in self.targets}
        starts = sorted(self.groups, key=len, reverse=True)
        self.anchor = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(map(re.escape, starts)) + ")", re.I)

    def _at(self, text, start, first):
        pattern, forms = self.groups[first]
        m = pattern.match(text, start)
        if m and ends_word(text, m.end()):
            return self.targets[forms[int(m.lastgroup[1:])]], m.end()
        for f in forms:
            m = self.single[f].match(text, start)
            if m and ends_word(text, m.end()):
                return self.targets[f], m.end()
        return None

    def find(self, text):
        """[(name, start, end, matched text)], longest match first, without overlaps. The text must be prepared."""
        out, pos = [], 0
        while a := self.anchor.search(text, pos):
            start, first = a.start(), a.group(0).lower()
            best = self._at(text, start, first) if first in self.groups else None
            pos = start + 1
            if best and not (best[0].startswith("gpt") and COMPOUND_LEFT.search(text[max(0, start - 12):start])):
                out.append((best[0], start, best[1], text[start:best[1]]))
                pos = best[1]
        return out


# ---------------------------------------------------------------- misspellings
class MisspellingMatcher:
    """Replaces one misspelled family word at a time and searches the text around it."""

    def __init__(self, variants, family_of=None):
        self.variants = variants
        self.family_of = family_of or json.loads(MISSPELLINGS.read_text())["map"].get

    def find(self, text):
        """[(name, start, end, matched text, misspelled word, family)]"""
        out = []
        for word in re.finditer(r"[A-Za-z]+", text):
            low = word.group(0).lower()
            family = self.family_of(low)
            if not family:
                continue
            left, right = max(0, word.start() - 40), min(len(text), word.end() + 40)
            window = text[left:word.start()] + family + text[word.end():right]
            w0 = word.start() - left
            shift = len(family) - (word.end() - word.start())
            for name, s, e, _ in self.variants.find(window):
                if s > w0 or e < w0 + len(family) or not (counted(name) or name == "chatgpt"):
                    continue
                # a version or another model word must stand next to the family word
                if family != "chatgpt" and not [p for p in re.split(r"[-.]", name) if p and p != family]:
                    continue
                out.append((name, left + s, left + e - shift, text[left + s:left + e - shift], low, family))
        return out
