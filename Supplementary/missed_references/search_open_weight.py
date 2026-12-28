#!/usr/bin/env python3
"""
Supplementary Note 5: open-weight model families named in each paper (references left out).

Families are searched in the order listed. A match is masked before the next family is searched, so "Code Llama" is not
also counted as "Llama". Families whose name has another common meaning (marked True, such as OPT, Phi, Yi, Falcon, BLOOM,
T5 and GLM) are counted only next to a size, a version or a model-specific word.

Usage: python search_open_weight.py [markdown folder]
Output: results/open_weight_families.csv
"""
import re
import sys
from multiprocessing import Pool

import name_matching as N
from name_matching import corpus_files, file_label, prepare, read_text
from md_processor import extract_text_excluding_references  # code/ is on the path after name_matching

L, R = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])"
SZ = r"\d+(?:\.\d+)?\s?[BbMm]"
I = re.I
# (family, pattern, flags, needs a size, version or model-specific word)
FAMILIES = [
    ("CodeLlama", L + r"code[-\s]?llama" + R, I, False),
    ("TinyLlama", L + r"tiny[-\s]?llama" + R, I, False),
    ("LLaVA", L + r"llava[\w.-]*", I, False),
    ("LLaMA", L + r"(?:open[-\s]?)?llama(?:[-\s]?\d(?:\.\d)?)?" + r"(?![A-Za-z])", I, False),
    ("Alpaca", L + r"alpaca(?![-_\s]?(?:eval|farm|data|dataset|gpt-?4|cleaned|instruction|format|style|template))" + R, I, True),
    ("Vicuna", L + r"vicuna(?![-\s]?bench)" + R, I, False),
    ("Mixtral", L + r"mixtral" + R, I, False),
    ("Mistral", L + r"mistral" + R, I, False),
    ("Qwen", L + r"(?:qwen[\w.-]*|qwq)" + R, I, False),
    ("DeepSeek", L + r"deepseek[\w.-]*", I, False),
    ("Gemma", L + r"gemma(?:[-\s]?\d(?:\.\d)?)?" + R, I, False),
    ("Phi", r"(?<![\\A-Za-z0-9])[Pp]hi-(?:1\.5|1|2|3\.5|3|4)(?![\d])", 0, True),
    ("OLMo", r"(?<![A-Za-z0-9])(?:OLMoE?|OLMo-?\d[\w.-]*|olmo-\d[\w.-]*)" + R, 0, True),
    ("Falcon", L + r"falcon(?:[-\s]?(?:" + SZ + r"|mamba|2|3|h1|llm|instruct|180b|40b|7b))" + R, I, True),
    ("MPT", L + r"mpt[-\s]?(?:7|30)b(?:[-\w]*)?" + R, I, True),
    ("BLOOM", r"(?<![A-Za-z0-9])(?:BLOOMZ?|bloomz|[Bb]loom[-\s]?(?:" + SZ + r"|7b1|1b1|1b7))" + R, 0, True),
    ("OPT", r"(?<![A-Za-z0-9])OPT[-\s]?(?:" + SZ + r"|IML)" + R, 0, True),
    ("Pythia", L + r"pythia(?:[-\s]?(?:" + SZ + r"|suite|deduped|models?))" + R, I, True),
    ("GPT-NeoX", L + r"gpt[-\s]?neox?(?:-\d+(?:\.\d+)?[bm])?" + R, I, False),
    ("GPT-J", L + r"gpt[-\s]?j(?:-6b)?" + R, I, False),
    ("GPT-2", L + r"(?:distil)?gpt[-\s]?2(?:[-\s](?:small|medium|large|xl))?" + R, I, False),
    ("T5", L + r"(?:(?:flan|code|long)[-\s]?t5|mt5|byt5|t5[-\s](?:small|base|large|xl|xxl|3b|11b|v1\.1)|t5(?=\s+(?:model|encoder|decoder|tokenizer|checkpoint)))" + R, I, True),
    ("Yi", r"(?<![A-Za-z0-9])Yi-(?:" + SZ + r"|1\.5|VL|Large|Lightning|Coder)" + R, 0, True),
    ("InternLM", L + r"internlm[\w.-]*", I, False),
    ("InternVL", L + r"internvl[\w.-]*", I, False),
    ("Baichuan", L + r"baichuan[\w.-]*", I, False),
    ("ChatGLM/GLM", r"(?<![A-Za-z0-9])(?:[Cc]hat[Gg][Ll][Mm][\w.-]*|GLM-(?:\d+(?:\.\d+)?[Bb]?|4V)[\w.-]*)", 0, True),
    ("StarCoder", L + r"starcoder[\w.-]*", I, False),
    ("Zephyr", L + r"zephyr[-\s]?7b[\w.-]*", I, True),
    ("WizardLM", L + r"wizard(?:lm|coder|math)[\w.-]*", I, False),
    ("Dolly", L + r"dolly[-\s]?(?:v?2|12b|3b|7b)" + R, I, True),
    ("StableLM", L + r"stablelm[\w.-]*", I, False),
    ("RedPajama-INCITE", L + r"redpajama[-\s]incite[\w.-]*", I, False),
    ("Cerebras-GPT", L + r"cerebras[-\s]gpt" + R, I, False),
    ("Nemotron", L + r"nemotron[\w.-]*", I, False),
    ("Granite", L + r"granite[-\s]?(?:\d|code)[\w.-]*", I, True),
    ("SmolLM", L + r"smollm[\w.-]*", I, False),
    ("RWKV", L + r"rwkv[\w.-]*", I, False),
    ("DBRX", r"(?<![A-Za-z0-9])DBRX" + R, 0, True),
    ("Jamba", r"(?<![A-Za-z0-9])Jamba(?:-1\.5[\w.-]*|-v0\.1)?" + R, 0, True),
    ("MiniCPM", L + r"minicpm[\w.-]*", I, False),
    ("CogVLM", L + r"cog(?:vlm|agent)[\w.-]*", I, False),
    ("IDEFICS", L + r"idefics[\w.-]*", I, False),
    ("BLIP-2/InstructBLIP", L + r"(?:instruct[-\s]?blip|blip[-\s]?2)" + R, I, False),
    ("MiniGPT-4", L + r"minigpt[-\s]?(?:4v?|v2)" + R, I, False),
    ("Grok-1", r"(?<![A-Za-z0-9])Grok-1" + R, 0, False),
    ("Command R", L + r"command[-\s]r\+?(?![A-Za-z])", I, True),
    ("Galactica", L + r"galactica" + R, I, False),
    ("Llemma", L + r"llemma" + R, I, False),
    ("SantaCoder", L + r"santacoder" + R, I, False),
    ("OpenChat", L + r"openchat[\w.-]*", I, False),
    ("Koala", L + r"koala[-\s]?13b" + R, I, True),
    ("Guanaco", L + r"guanaco[-\s]?\d+b" + R, I, True),
    ("Orca 2", L + r"orca[-\s]?2" + R, I, True),
    ("Nous-Hermes", L + r"nous[-\s]?hermes[\w.-]*", I, False),
    ("SOLAR", L + r"solar[-\s]?10\.7b[\w.-]*", I, True),
    ("XGen", L + r"xgen[-\s]?7b[\w.-]*", I, True),
    ("Molmo", r"(?<![A-Za-z0-9])Molmo" + R, 0, True),
    ("Pixtral", L + r"pixtral[\w.-]*", I, False),
]
COMPILED = [(family, re.compile(pattern, flags)) for family, pattern, flags, _ in FAMILIES]


def find_families(text):
    found = set()
    for family, pattern in COMPILED:
        text, n = pattern.subn(lambda m: " " * len(m.group(0)), text)
        if n:
            found.add(family)
    return sorted(found)


def process(path):
    return {"File": file_label(path), "open_weight_families": ", ".join(find_families(prepare(extract_text_excluding_references(read_text(path)))))}


def main():
    files = corpus_files(sys.argv[1] if len(sys.argv) > 1 else N.CORPUS)
    with Pool() as pool:
        rows = [r for r in pool.imap(process, files, chunksize=20) if r["open_weight_families"]]
    if not rows:
        sys.exit("No Markdown files found, or no names in them.")
    N.write_csv(N.RESULTS / "open_weight_families.csv", rows)
    print(f"{len(files):,} papers searched, {len(rows):,} name an open-weight family")


if __name__ == "__main__":
    main()
