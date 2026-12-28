#!/usr/bin/env python3
"""
Tables of Supplementary Note 5 from the files in this folder and ../data: names found at each search step, the most common misspellings,
the inserted misspellings, and open-weight models. Output: results/note5_results.txt
"""
import math
import re
from collections import Counter, defaultdict

import name_matching as N

STEPS = ("Original search (257 names)", "Full list (288 names counted)", "With formatting variants and prose names", "With misspellings")


def split(cell):
    return [x for x in cell.split(", ") if x]


def year(label):
    return re.search(r"(?:aaai|iclr|icml|neurips)_(\d{4})[_/]", label, re.I).group(1)


def table(rows, head):
    rows = [list(map(str, r)) for r in [head, *rows]]
    w = [max(len(r[i]) for r in rows) for i in range(len(head))]
    lines = ["  ".join(c.ljust(w[0]) if i == 0 else c.rjust(w[i]) for i, c in enumerate(r)).rstrip() for r in rows]
    return "\n".join([lines[0], "-" * len(lines[0]), *lines[1:]])


def share(a, b):
    return f"{a:,} ({100 * a / b:.1f}%)"


def interval(k, n, z=1.959963984540054):
    """95% Wilson interval."""
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"[{100 * (mid - half):.1f}, {100 * (mid + half):.1f}]"


def steps():
    """Per step: {paper row: names} and the papers that say ChatGPT in their methods, experiments or results."""
    names = [{}, {}, {}, {}]
    name = {r["normalized_name"]: r["name"] for r in N.ROWS}
    original = {r["name"] for r in N.ROWS if r["in_repository_search"] == "yes"}
    for i, r in enumerate(N.read_csv(N.DATA / "paper_text_search_results.csv"), 1):
        found = {name[k] for k in split(r["Keywords Matched"])}
        for k, s in enumerate((found & original, found)):
            if s:
                names[k][i] = s
    main = {int(r["Paper_Row"]) for r in N.read_csv(N.DATA / "chatgpt_section_search.csv") if any(int(r[f"{s}_matches"]) for s in ("methods", "experiments", "results"))}
    chatgpt = [main, main, set(), set()]
    for r in N.read_csv(N.HERE / "name_variant_results.csv"):
        for k, step in ((2, "formatting"), (3, "misspellings")):
            if r[f"names_with_{step}"]:
                names[k][int(r["Paper_Row"])] = set(split(r[f"names_with_{step}"]))
            if int(r[f"chatgpt_with_{step}"]):
                chatgpt[k].add(int(r["Paper_Row"]))
    return names, chatgpt


def results():
    names, chatgpt = steps()
    total = len(N.read_csv(N.DATA / "paper_text_search_results.csv"))
    dead = {r["name"] for r in N.ROWS if r["shut_down_by_2026_02_13"] == "yes"}
    out = [("Papers found at each search step", table([[t, share(len(n), total), f"{sum(bool(s & dead) for s in n.values()):,}", f"{len(c - set(n)):,}"]
            for t, n, c in zip(STEPS, names, chatgpt)], ["Search", "Naming a closed-source model", "Naming a shut-down model", "ChatGPT-only"]))]

    mentions, papers = Counter(), Counter()
    for r in N.read_csv(N.HERE / "name_variant_results.csv"):
        for part in filter(None, r["misspelled_words"].split("; ")):
            word, n = part.rsplit(": ", 1)
            mentions[word] += int(n)
            papers[word] += 1
    out.append(("Most common misspellings", table([[w, n, papers[w]] for w, n in sorted(mentions.items(), key=lambda x: (-x[1], -papers[x[0]], x[0]))[:20]], ["Word -> family", "Mentions", "Papers"])))

    cases = N.read_csv(N.HERE / "inserted_misspellings.csv")
    groups = [("All errors", cases), ("Errors the rule is designed to find", [c for c in cases if not c["outside_the_rule"]])]
    groups += [(f"  {t}", [c for c in cases if c["error_type"] == t]) for t in ("insertion", "deletion", "substitution", "transposition")]
    rows = []
    for t, g in groups:
        k = sum(int(c["recovered"]) for c in g)
        rows.append([t, f"{k} of {len(g):,}", f"{100 * k / len(g):.1f}%", interval(k, len(g))])
    out.append(("Inserted misspellings found", table(rows, ["Errors", "Found", "Share", "95% interval"])))

    label = [r["File"] for r in N.read_csv(N.DATA / "paper_text_search_results.csv")]
    llm, open_weight = set(), set()
    families = defaultdict(int)
    for r in N.read_csv(N.HERE / "open_weight_results.csv"):
        i = int(r["Paper_Row"])
        if r["llm_related"] == "1":
            llm.add(i)
        for f in filter(None, r["open_weight_families"].split(", ")):
            open_weight.add(i)
            families[f] += 1
    closed, rows = set(names[3]), []
    for y in (*N.YEARS, "Total"):
        e = {i for i in llm if y == "Total" or year(label[i - 1]) == y}
        rows.append([y, f"{len(e):,}", *(share(len(s), len(e)) for s in (e & closed - open_weight, e & closed & open_weight, (e & open_weight) - closed, e - closed - open_weight))])
    out.append(("LLM-related papers", table(rows, ["Year", "Papers", "Closed-source only", "Both", "Open-weight only", "Neither"])))
    out.append(("LLM-related papers naming a closed-source model, main search", share(len(llm & set(names[1])), len(llm))))
    out.append((f"Open-weight families ({len(open_weight):,} papers)", table([[f, f"{n:,}"] for f, n in sorted(families.items(), key=lambda x: (-x[1], x[0]))], ["Family", "Papers"])))
    return out


def main():
    text = "\n\n".join(f"{t}\n\n{b}" for t, b in results()) + "\n"
    N.RESULTS.mkdir(exist_ok=True)
    (N.RESULTS / "note5_results.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
