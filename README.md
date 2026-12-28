# AI Deprecation Study

Data and code accompanying the paper **"Closed-Source Model Deprecation and the
Reproducibility of Machine Learning Research."**

The study quantifies how much published machine learning research depends on
closed-source models from OpenAI, Anthropic, and Google, and how much of that
research is non-reproducible because the models were shut down or were not named
exactly. Model names are extracted from paper text and linked code and
cross-referenced against official provider deprecation schedules.

## Repository structure

| Directory | Corpus | Summary |
|---|---|---|
| [`Supplementary/`](Supplementary) | 42,384 papers at AAAI, NeurIPS, ICLR, and ICML (2022-2025) | Primary analysis. Keyword lists, deprecation registry, search and inference code, search results, the stratified usage audit, the census of deprecated models, and the checks for missed references. |
| [`Nature_Machine_Intelligence/`](Nature_Machine_Intelligence) | 439 *Nature Machine Intelligence* articles (2022-2025) | Journal cross-check. Applies the same pipeline to a journal venue, extending the search to separately published supplementary PDFs and code. |

Each directory has its own `README.md` documenting every file.

## Headline findings

**Conferences (primary corpus).** 5,778 of 42,384 papers (13.6%) reference a
closed-source model; usage grows from 2.6% of papers in 2022 to 21.6% in 2025.
3,661 papers (8.6%) are non-reproducible: 833 reference a model that has already
been shut down, 263 name only "ChatGPT", and 2,565 report only a base model name
without a recoverable dated version. These counts use a cutoff of 13 February 2026.

**Nature Machine Intelligence (cross-check).** Combining main text, supplementary
PDFs, and supplementary code, 42 of 424 converted articles (9.9%) reference a
specific closed-source model, rising from 2.2% in 2022 to 18.5% in 2025, with 6
articles referencing a model shut down by 13 February 2026 or with an announced
shutdown date through September 2026. The supplementary material
alone surfaces 7 of the 42 matched articles, confirming that the pattern is not
specific to conferences.

## Method (shared pipeline)

1. Collect all papers/articles and convert them to Markdown with
   [Docling](https://github.com/DS4SD/docling), preserving section boundaries.
2. Search the text (references section excluded) for closed-source model names,
   with compound-token and mathematical-notation filtering. The conference search
   uses 294 names, of which 288 are counted. The *Nature Machine Intelligence*
   search uses an earlier list of 248 names.
3. For code, walk every ASCII-readable file in the linked repositories or
   supplementary code and match the names. The conference repository search uses
   an earlier list of 257 names.
4. Cross-reference every detected model against a deprecation registry frozen at
   2026-02-13.

The paper PDFs and their Markdown text are not included. The README of each
directory lists the steps that need them.

## Citation

If you use this data or code, please cite the accompanying paper. See each
subdirectory's `README.md` for file-level detail and reproduction steps.

## License

See [`LICENSE`](LICENSE).
