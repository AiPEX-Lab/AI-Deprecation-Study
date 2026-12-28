# Supplementary Material

This directory contains the data and code for the conference analysis in the
paper "Closed-Source Model Deprecation and the Reproducibility of Machine
Learning Research." Each file is paired below with the Supplementary Note that
uses it. Supplementary Note 3 (scope) has no files, and the files for
Supplementary Note 4 are in
[`../Nature_Machine_Intelligence/`](../Nature_Machine_Intelligence).

## Directory Layout

```
Supplementary/
├── keywords/           (name lists, deprecation registry, broad-term list)
├── code/               (sampling, search, extraction, and inference scripts)
├── data/               (outputs of the search pipeline)
├── audit/              (locked stratified sample and labeled audit results)
├── census/             (labeled deprecated-model census)
└── missed_references/  (formatting variants, misspellings, open-weight models)
```

## File Index

### keywords/

| File | Note | Description |
|---|---|---|
| `model_names_294.csv` | 1 | The 294 searched names with provider, class (`exact`, `base`, or `generic`; the 6 generic names are not counted), shutdown date, and shut-down flag. `flag_source` says whether a flag comes from the registry or from the hand-added list in `code/extract_results.py`. `in_repository_search` marks the 257 names used for the repository search, and `in_248_name_list` marks the names in the two lists below. |
| `keywords_active.txt`, `keywords_updated.txt` | 1 | Two earlier name lists (248 unique names together). |
| `general_llm_terms.txt` | 1 | The 81 LLM/VLM terms searched in titles and abstracts. |
| `deprecation_registry.csv` | 1 | Shutdown dates published by the providers. |

### code/

| File | Note | Description |
|---|---|---|
| `extract_results.py` | 1, 2 | Master analysis script: Table 1, the provider, model, and repository counts, and the census tables. |
| `search_md_files.py` | 1 | Name search in the paper text. Produces `data/paper_text_search_results.csv`. |
| `search_names_by_section.py` | 1 | Names in the methods, experiments, and results sections. Produces `data/paper_names_by_section.csv`. |
| `search_chatgpt_by_section.py` | 1 | "ChatGPT" mentions by section. Produces `data/chatgpt_section_search.csv`. |
| `search_abstract_title.py` | 1 | Title-and-abstract search for the broad LLM terms (16,063 papers). |
| `md_processor.py`, `text_utils.py` | 1 | Shared functions: references exclusion, compound-token exclusion, o1/o3 handling, and text normalization. |
| `github_keyword_search.py` | 1 | Repository search, step 1: clones the linked repositories and searches them for the names. |
| `recheck_github_repos.py`, `recheck_ratelimited_repos.py` | 1 | Steps 2 and 3: check again the repositories that could not be opened. |
| `search_recovered_repos.py`, `retry_subdir_repos.py` | 1 | Steps 4 and 5: clone and search the repositories recovered by these checks. |
| `combine_github_results.py` | 1 | Step 6: combines the results. Produces `data/github_repository_keywords.csv`. |
| `draw_stratified_sample.py` | 1 | Draws the 1,000-paper audit sample (seed 42). |
| `analyze_stratified_sample.py` | 1 | Audit estimates with bootstrap confidence intervals. |
| `extract_deprecation_evidence.py` | 2 | Lists every pair of a paper and a shut-down name, with the text around it. |

### data/

| File | Note | Description |
|---|---|---|
| `paper_text_search_results.csv` | 1 | Names found in each of the 42,384 papers. |
| `paper_names_by_section.csv` | 1 | Names in the methods, experiments, and results sections of the 5,778 matched papers. |
| `chatgpt_section_search.csv` | 1 | "ChatGPT" mentions by section, one row per paper. |
| `github_repository_keywords.csv` | 1 | The 26,783 repository entries, whether each could be opened, and the names found in it. |
| `github_analysis_report.txt` | 1 | Summary of the repository analysis. |

`Paper_Row` is the row number of the paper in `paper_text_search_results.csv`,
starting at 1. Use it to join files, because some papers share the same `File` label.

### audit/

| File | Note | Description |
|---|---|---|
| `audit_locked_sample.csv` | 1 | The 1,000-paper sample with strata and weights. |
| `audit_locked_sample_summary.txt` | 1 | Population, sample size, and weight of each stratum. |
| `audit_labels_final.csv` | 1 | Label and reasoning note for each sampled paper. |

The sample was drawn from the original search results (4,817 papers), which are in the
[earlier version of this repository](https://github.com/AiPEX-Lab/AI-Deprecation-Study/blob/2c5a1c42d85f1b1921d6bde7fb47b8ce631f351e/Supplementary/data/paper_text_search_results.csv).

### census/

| File | Note | Description |
|---|---|---|
| `deprecation_labels_final.csv` | 2 | All 1,283 pairs of a paper and a shut-down name, covering 833 papers, with label and reasoning note. `Paper` numbers the papers in random order, for the counts by paper. It is not the same as `Paper_Row`. |

An AI agent took part in labeling the 275 added pairs (D1009 to D1283), as described in
Supplementary Note 2. In these pairs, `Window_Count` counts every mention, including other
written forms of the name, and `Sections_Hit` is cut at 300 characters.

### missed_references/

| File | Note | Description |
|---|---|---|
| `note5_results.py` | 5 | Produces the tables of Supplementary Note 5 from the files below. |
| `name_matching.py` | 5 | Shared matching functions. |
| `search_name_variants.py`, `name_variant_results.csv` | 5 | Names found when formatting variants and misspellings are also searched. |
| `formatting_variants.csv` | 5 | Other written forms of the names. |
| `build_misspelling_map.py`, `misspelling_map.json` | 5 | Misspelled words and the model family each one stands for. |
| `insert_misspellings.py`, `inserted_misspellings.csv` | 5 | The 1,000 inserted misspellings and whether each was found. |
| `search_open_weight.py`, `open_weight_results.csv` | 5 | LLM-related papers and the open-weight model families they name. |

## Dates and Provider Counts

| Component | Date |
|---|---|
| Paper files searched | 2026-01-26 |
| Repository search and accessibility checks | 2026-02-12 |
| Cutoff for shut-down models | 2026-02-13 |

Shutdown dates were recorded from the official provider pages as of 13 February 2026,
and current pages may differ. The *Nature Machine Intelligence* results also count
shutdowns announced through September 2026.

Five Google embedding names are grouped under OpenAI or "Other" in the provider counts.
This changes any provider's paper count by at most 2.

## Reproducing the Results

Python 3.10 or later. These scripts need only the files in this directory and the
standard library. They write to `results/`.

```
python code/extract_results.py
python code/analyze_stratified_sample.py
python missed_references/note5_results.py
```

`code/draw_stratified_sample.py` needs the original search results linked above.

The other scripts need the paper text, which is not included for size and licensing
reasons; their outputs are provided. To run them, put the Markdown files in `markdown/`,
with one folder per venue and year (such as `markdown/aaai_2022/`), or give the folder as
the first argument. `build_misspelling_map.py` and `insert_misspellings.py` also need the
package `rapidfuzz` and the word list `/usr/share/dict/american-english`.
`insert_misspellings.py` must be run after `search_name_variants.py`.
