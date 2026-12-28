#!/usr/bin/env python3
"""
Extract and verify all results needed for the paper.
Reads CSVs and produces a comprehensive results report.
"""

import csv
import re
import os
from collections import Counter, defaultdict
from datetime import datetime

# ─── File paths ───
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEARCH_RESULTS  = os.path.join(ROOT, "data", "paper_text_search_results.csv")
SECTION_NAMES   = os.path.join(ROOT, "data", "paper_names_by_section.csv")
CHATGPT_SECTION = os.path.join(ROOT, "data", "chatgpt_section_search.csv")
GITHUB_COMBINED = os.path.join(ROOT, "data", "github_repository_keywords.csv")
CENSUS_LABELS   = os.path.join(ROOT, "census", "deprecation_labels_final.csv")
NAME_LIST       = os.path.join(ROOT, "keywords", "model_names_294.csv")
DEPRECATIONS    = os.path.join(ROOT, "keywords", "deprecation_registry.csv")
OUTPUT_FILE     = os.path.join(ROOT, "results", "EXTRACTED_RESULTS.md")

# ─── Exact vs Base model name lists ───
with open(NAME_LIST, 'r', encoding='utf-8') as f:
    MODEL_NAMES = list(csv.DictReader(f))
EXACT_MODELS = {r['name'] for r in MODEL_NAMES if r['class'] == 'exact'}
BASE_MODELS = {r['name'] for r in MODEL_NAMES if r['class'] == 'base'}

# ─── Deprecated model names (from Deprecations.csv, only actual model names) ───
DEPRECATED_MODELS_LIST = [
    "chatgpt-4o-latest", "codex-mini-latest", "dall-e-2", "dall-e-3",
    "gpt-4-0314", "gpt-4-1106-preview", "gpt-4-0125-preview",
    "gpt-3.5-turbo-instruct", "babbage-002", "davinci-002", "gpt-3.5-turbo-1106",
    "gpt-4o-realtime-preview", "gpt-4o-realtime-preview-2025-06-03",
    "gpt-4o-realtime-preview-2024-12-17", "gpt-4o-mini-realtime-preview",
    "gpt-4o-audio-preview", "gpt-4o-mini-audio-preview",
    "gpt-4o-realtime-preview-2024-10-01", "gpt-4o-audio-preview-2024-10-01",
    "text-moderation-007", "text-moderation-stable", "text-moderation-latest",
    "o1-preview", "o1-mini", "gpt-4.5-preview",
    "gpt-4-32k", "gpt-4-32k-0613", "gpt-4-32k-0314",
    "gpt-4-vision-preview", "gpt-4-1106-vision-preview",
    "gpt-3.5-turbo-0613", "gpt-3.5-turbo-16k-0613", "gpt-3.5-turbo-0301",
    "text-ada-001", "text-babbage-001", "text-curie-001",
    "text-davinci-001", "text-davinci-002", "text-davinci-003",
    "code-davinci-002", "text-davinci-edit-001", "code-davinci-edit-001",
    "text-similarity-ada-001", "text-search-ada-doc-001",
    "text-search-ada-query-001", "code-search-ada-code-001",
    "code-search-ada-text-001", "text-similarity-babbage-001",
    "text-search-babbage-doc-001", "text-search-babbage-query-001",
    "code-search-babbage-code-001", "code-search-babbage-text-001",
    "text-similarity-curie-001", "text-search-curie-doc-001",
    "text-search-curie-query-001", "text-similarity-davinci-001",
    "text-search-davinci-doc-001", "text-search-davinci-query-001",
    "code-davinci-001", "code-cushman-002", "code-cushman-001",
    # Anthropic
    "claude-3-7-sonnet-20250219", "claude-3-5-haiku-20241022",
    "claude-3-5-sonnet-20240620", "claude-3-5-sonnet-20241022",
    "claude-3-opus-20240229", "claude-2.0", "claude-2.1",
    "claude-3-sonnet-20240229", "claude-1.0", "claude-1.1",
    "claude-1.2", "claude-1.3", "claude-instant-1.0",
    "claude-instant-1.1", "claude-instant-1.2",
    # Gemini
    "gemini-1.5-pro-001", "gemini-1.5-pro-002",
    "gemini-1.5-flash-001", "gemini-1.5-flash-002",
    "gemini-1.0-pro-001", "gemini-1.0-pro-002", "gemini-1.0-pro-vision-001",
    "text-bison", "chat-bison", "code-gecko",
    "textembedding-gecko@002", "textembedding-gecko@001",
    "textembedding-gecko@003", "textembedding-gecko-multilingual@001",
    "gpt-4-turbo-preview", "gpt-4-turbo-preview-completions",
]

# Also load the deprecation dates mapping
DEPRECATION_DATES = {}
ALREADY_DEPRECATED = set()  # Deprecated before today (2026-02-13)
FUTURE_DEPRECATED = set()   # Announced but not yet enacted


def load_deprecation_dates():
    """Load deprecation dates from CSV."""
    global DEPRECATION_DATES, ALREADY_DEPRECATED, FUTURE_DEPRECATED
    today = datetime(2026, 2, 13)
    with open(DEPRECATIONS, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            model = row['Model / System'].strip()
            date_str = row['Shutdown date'].strip()
            # Skip API endpoints and non-model entries
            if model.startswith('/v1/') or model.startswith('OpenAI-Beta') or \
               model.startswith('Assistants') or model.startswith('New fine-tuning'):
                continue
            try:
                shutdown_date = datetime.strptime(date_str, '%m/%d/%Y')
                DEPRECATION_DATES[model] = shutdown_date
                if shutdown_date <= today:
                    ALREADY_DEPRECATED.add(model)
                else:
                    FUTURE_DEPRECATED.add(model)
            except ValueError:
                pass


def extract_venue_year(filepath):
    """Extract venue and year from file path."""
    # Pattern: .../output/venue_year/... or from paper_name column
    parts = filepath.replace('\\', '/').split('/')
    for part in parts:
        match = re.match(r'(aaai|neurips|iclr|icml)_(\d{4})', part, re.IGNORECASE)
        if match:
            return match.group(1).upper(), int(match.group(2))
    # Try from filename
    for part in parts:
        match = re.match(r'(AAAI|NeurIPS|ICLR|ICML)[_-](\d{4})', part)
        if match:
            return match.group(1).upper(), int(match.group(2))
    return "UNKNOWN", None


def normalize_keyword(kw):
    """Normalize keyword for matching (remove hyphens, underscores, dots, lowercase)."""
    return re.sub(r'[-_\s@*.]', '', kw.lower())


def get_provider(keyword):
    """Determine provider from keyword. Handles both normalized and raw forms."""
    kw_lower = normalize_keyword(keyword)
    # Anthropic first (to not match 'claude' as openai)
    if kw_lower.startswith('claude'):
        return 'Anthropic'
    # Google
    google_prefixes = ['gemini', 'textbison', 'chatbison', 'codegecko',
                       'textembeddinggecko', 'palm', 'imagen', 'veo',
                       'embeddinggecko', 'gemma', 'lyria', 'multimodal']
    for prefix in google_prefixes:
        if kw_lower.startswith(prefix):
            return 'Google'
    # OpenAI
    openai_prefixes = ['gpt', 'o1', 'o3', 'o4', 'dall', 'textdavinci', 'textada',
                       'textbabbage', 'textcurie', 'codedavinci', 'codecushman',
                       'textembedding', 'textsearch', 'textsimilarity', 'codesearch',
                       'textmoderation', 'babbage', 'davinci', 'chatgpt', 'codex',
                       'whisper', 'tts', 'sora', 'omnimoderation', 'computeruse',
                       'gptimage', 'gptaudio', 'gptrealtime']
    for prefix in openai_prefixes:
        if kw_lower.startswith(prefix):
            return 'OpenAI'
    return 'Other'


def base_name_of(exact_name):
    """Longest base name that starts a dated name, such as gpt-4o for gpt-4o-2024-08-06."""
    bases = [b for b in BASE_MODELS if exact_name == b or exact_name.startswith(b + '-')]
    return max(bases, key=len) if bases else None


def main():
    load_deprecation_dates()
    output_lines = []

    def out(line=""):
        output_lines.append(line)
        print(line)

    out("=" * 80)
    out("COMPLETE EXTRACTED RESULTS")
    out(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    out("=" * 80)

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 1: Model Name Extraction Results
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 1: MODEL NAME EXTRACTION RESULTS")
    out("=" * 80)

    total_files = 0
    files_with_matches = 0
    total_matches = 0
    keyword_counter = Counter()  # keyword -> total occurrences
    keyword_file_counter = Counter()  # keyword -> number of files
    year_files = defaultdict(int)  # year -> total files
    year_match_files = defaultdict(int)  # year -> files with matches
    year_matches = defaultdict(int)  # year -> total matches
    venue_files = defaultdict(int)
    venue_match_files = defaultdict(int)
    venue_matches = defaultdict(int)
    provider_matches = Counter()
    provider_files = defaultdict(set)  # provider -> set of files

    # Track per-file keywords for deprecation and exact/base analysis later
    file_keywords_map = {}  # filepath -> list of keywords
    file_venue_year = {}  # filepath -> (venue, year)
    paper_by_row = {}  # row number -> filepath

    with open(SEARCH_RESULTS, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_files += 1
            # Some papers share the same File label, so the row number is part of the key
            filepath = f"{total_files}/{row['File']}"
            unique_kw = int(row['Unique Keywords Found'])
            matches = int(row['Total Matches'])
            keywords_str = row.get('Keywords Matched', '').strip()

            venue, year = extract_venue_year(filepath)
            file_venue_year[filepath] = (venue, year)
            paper_by_row[total_files] = filepath

            if year:
                year_files[year] += 1
            venue_files[venue] += 1

            if unique_kw > 0 and matches > 0:
                files_with_matches += 1
                total_matches += matches

                if year:
                    year_match_files[year] += 1
                    year_matches[year] += matches
                venue_match_files[venue] += 1
                venue_matches[venue] += matches

                # Parse keywords
                if keywords_str:
                    keywords = [k.strip() for k in keywords_str.split(',') if k.strip()]
                    file_keywords_map[filepath] = keywords
                    for kw in keywords:
                        keyword_file_counter[kw] += 1
                        provider = get_provider(kw)
                        provider_files[provider].add(filepath)

                    # Parse match details for per-keyword counts
                    # Format: "keyword1: count1; keyword2: count2"
                    match_details = row.get('Match Details', '').strip()
                    if match_details:
                        for part in match_details.split(';'):
                            part = part.strip()
                            if ':' in part:
                                kw_part, count_part = part.rsplit(':', 1)
                                kw_part = kw_part.strip()
                                try:
                                    count = int(count_part.strip())
                                    keyword_counter[kw_part] += count
                                    provider = get_provider(kw_part)
                                    provider_matches[provider] += count
                                except ValueError:
                                    pass

    pct = (files_with_matches / total_files * 100) if total_files else 0
    out(f"\nFiles processed: {total_files:,}")
    out(f"Files with matches: {files_with_matches:,} / {total_files:,} ({pct:.1f}%)")
    out(f"Total keyword matches: {total_matches:,}")

    out("\n--- Top 30 Model Names by Occurrence Count ---")
    for kw, count in keyword_counter.most_common(30):
        file_count = keyword_file_counter.get(kw, 0)
        out(f"  {kw}: {count:,} occurrences ({file_count:,} files)")

    out("\n--- Top 30 Model Names by File Count ---")
    for kw, count in keyword_file_counter.most_common(30):
        occ = keyword_counter.get(kw, 0)
        out(f"  {kw}: {count:,} files ({occ:,} occurrences)")

    out("\n--- Breakdown by Provider ---")
    for provider in ['OpenAI', 'Anthropic', 'Google', 'Other']:
        match_count = provider_matches.get(provider, 0)
        file_count = len(provider_files.get(provider, set()))
        out(f"  {provider}: {match_count:,} occurrences, {file_count:,} files")

    out("\n--- Breakdown by Year ---")
    for year in sorted(year_files.keys()):
        total_y = year_files[year]
        match_y = year_match_files.get(year, 0)
        matches_y = year_matches.get(year, 0)
        pct_y = (match_y / total_y * 100) if total_y else 0
        out(f"  {year}: {match_y:,} / {total_y:,} files ({pct_y:.1f}%), {matches_y:,} total matches")

    out("\n--- Breakdown by Conference ---")
    for venue in sorted(venue_files.keys()):
        if venue == "UNKNOWN":
            continue
        total_v = venue_files[venue]
        match_v = venue_match_files.get(venue, 0)
        matches_v = venue_matches.get(venue, 0)
        pct_v = (match_v / total_v * 100) if total_v else 0
        out(f"  {venue}: {match_v:,} / {total_v:,} files ({pct_v:.1f}%), {matches_v:,} total matches")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 2: Repository Analysis Results
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 2: REPOSITORY ANALYSIS RESULTS")
    out("=" * 80)

    gh_total = 0
    gh_accessible = 0
    gh_with_keywords = 0
    gh_kw_counter = Counter()
    gh_year_counter = defaultdict(int)
    gh_year_kw = defaultdict(int)
    gh_papers = set()
    gh_links_with_kw = set()
    gh_papers_with_kw = set()  # papers that have repo keywords
    gh_kw_papers = defaultdict(set)  # keyword -> papers
    gh_paper_keywords = defaultdict(set)  # paper -> keywords found in repo

    # Inaccessible repo tracking
    gh_inaccessible = 0
    gh_inacc_by_venue = Counter()
    gh_inacc_by_year = Counter()
    gh_total_by_venue = Counter()
    gh_total_by_year = Counter()
    gh_inacc_papers = set()  # paper names with inaccessible repos

    with open(GITHUB_COMBINED, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            gh_total += 1
            paper_name = paper_by_row[int(row['Paper_Row'])]
            venue, year_str = file_venue_year[paper_name]
            gh_papers.add(row['paper_name'])
            accessible = row.get('accessibility', '').strip().lower() == 'true'
            has_kw = row.get('has_keywords', '').strip().lower() == 'true'
            kw_str = row.get('exact_keywords_found', '').strip()

            gh_total_by_venue[venue] += 1
            try:
                yr = int(year_str)
                gh_total_by_year[yr] += 1
            except ValueError:
                pass

            if accessible:
                gh_accessible += 1
            else:
                gh_inaccessible += 1
                gh_inacc_by_venue[venue] += 1
                gh_inacc_papers.add(paper_name)
                try:
                    yr = int(year_str)
                    gh_inacc_by_year[yr] += 1
                except ValueError:
                    pass

            if has_kw:
                gh_with_keywords += 1
                gh_papers_with_kw.add(paper_name)
                gh_links_with_kw.add(row['github_link'].strip())
                if kw_str:
                    kws = [k.strip() for k in kw_str.split(',') if k.strip()]
                    gh_paper_keywords[paper_name].update(kws)
                    for kw in kws:
                        gh_kw_counter[kw] += 1
                        gh_kw_papers[kw].add(row['paper_name'])

            try:
                yr = int(year_str)
                gh_year_counter[yr] += 1
                if has_kw:
                    gh_year_kw[yr] += 1
            except ValueError:
                gh_year_counter['UNKNOWN'] += 1

    out(f"\nTotal repo entries: {gh_total:,}")
    out(f"Unique papers with at least one repo: {len(gh_papers):,}")
    out(f"Accessible repos: {gh_accessible:,}")
    out(f"Repos with confirmed keywords (after filtering): {gh_with_keywords:,}")
    out(f"Unique repos with confirmed keywords: {len(gh_links_with_kw):,}")
    out(f"Unique papers with confirmed keywords in a repo: {len(gh_papers_with_kw):,}")

    out("\n--- Top 20 Keywords Found in Repos ---")
    for kw, count in gh_kw_counter.most_common(20):
        out(f"  {kw}: {count:,} repos ({len(gh_kw_papers[kw]):,} papers)")

    # Check: repos with model references NOT found in paper text
    # Build a set of papers with PDF keyword matches
    pdf_papers_with_kw = set(file_keywords_map)

    repo_only_papers = []
    for paper_name in gh_papers_with_kw:
        if paper_name not in pdf_papers_with_kw:
            repo_only_papers.append(paper_name)

    out(f"\nRepos with model keywords NOT found in paper text: {len(repo_only_papers):,}")
    out("  (These are papers where the repo search found model usage not mentioned in the paper)")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 2b: Inaccessible Repository Analysis
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 2b: INACCESSIBLE REPOSITORY ANALYSIS")
    out("=" * 80)

    pct_inacc = (gh_inaccessible / gh_total * 100) if gh_total else 0
    out(f"\nTotal repos with reported GitHub links: {gh_total:,}")
    out(f"Accessible repos: {gh_accessible:,} ({gh_accessible/gh_total*100:.1f}%)")
    out(f"Inaccessible repos: {gh_inaccessible:,} ({pct_inacc:.1f}%)")

    out(f"\n--- Inaccessible Repos by Conference ---")
    for venue in ['AAAI', 'ICLR', 'ICML', 'NEURIPS']:
        total_v = gh_total_by_venue.get(venue, 0)
        inacc_v = gh_inacc_by_venue.get(venue, 0)
        if total_v > 0:
            pct_v = (inacc_v / total_v * 100)
            out(f"  {venue}: {inacc_v:,} / {total_v:,} ({pct_v:.1f}%)")

    out(f"\n--- Inaccessible Repos by Year ---")
    for year in sorted(gh_total_by_year.keys()):
        total_y = gh_total_by_year[year]
        inacc_y = gh_inacc_by_year.get(year, 0)
        pct_y = (inacc_y / total_y * 100) if total_y else 0
        out(f"  {year}: {inacc_y:,} / {total_y:,} ({pct_y:.1f}%)")

    # How many inaccessible repos had model keywords in the paper text?
    inacc_with_paper_kw = gh_inacc_papers & pdf_papers_with_kw
    inacc_without_paper_kw = gh_inacc_papers - pdf_papers_with_kw
    out(f"\n--- Inaccessible Repos + Paper Model Keywords ---")
    out(f"Inaccessible repos where paper text HAD model keywords: {len(inacc_with_paper_kw):,}")
    out(f"Inaccessible repos where paper text had NO model keywords: {len(inacc_without_paper_kw):,}")
    out(f"  (Papers with both inaccessible repos AND model keywords face compounded reproducibility risk)")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 3: Deprecation Cross-Referencing Results
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 3: DEPRECATION CROSS-REFERENCING RESULTS")
    out("=" * 80)

    # Build a normalized lookup for deprecated models
    deprecated_normalized = {}
    for model in ALREADY_DEPRECATED:
        deprecated_normalized[normalize_keyword(model)] = model
    future_deprecated_normalized = {}
    for model in FUTURE_DEPRECATED:
        future_deprecated_normalized[normalize_keyword(model)] = model

    # Also add common deprecated names not in the CSV but in the search keywords
    additional_deprecated = [
        "gpt-4-turbo-preview", "gpt-4-turbo-preview-completions",
        "gpt-3.5-turbo-0613", "gpt-3.5-turbo-16k-0613", "gpt-3.5-turbo-0301",
        "text-ada-001", "text-babbage-001", "text-curie-001",
        "text-davinci-001", "text-davinci-002", "code-davinci-002",
        "text-davinci-edit-001", "code-davinci-edit-001",
        "code-davinci-001", "code-cushman-002", "code-cushman-001",
        "claude-1.0", "claude-1.1", "claude-1.2", "claude-1.3",
        "claude-instant-1.0", "claude-instant-1.1", "claude-instant-1.2",
        "claude-2.0", "claude-2.1", "claude-3-sonnet-20240229",
        "claude-3-opus-20240229", "claude-3-5-sonnet-20241022",
        "claude-3-5-sonnet-20240620",
        "gemini-1.5-pro-001", "gemini-1.5-pro-002",
        "gemini-1.5-flash-001", "gemini-1.5-flash-002",
        "gemini-1.0-pro-001", "gemini-1.0-pro-002", "gemini-1.0-pro-vision-001",
        "text-bison", "chat-bison", "code-gecko",
        "textembedding-gecko@002", "textembedding-gecko@001",
    ]
    for m in additional_deprecated:
        deprecated_normalized[normalize_keyword(m)] = m

    # Count papers referencing deprecated models
    deprecated_keywords_found = Counter()  # deprecated keyword -> count of files
    papers_with_deprecated = set()
    papers_deprecated_by_year = defaultdict(set)
    papers_deprecated_by_provider = defaultdict(set)

    papers_with_future_deprecated = set()

    for filepath, keywords in file_keywords_map.items():
        venue, year = file_venue_year.get(filepath, ("UNKNOWN", None))
        has_deprecated = False
        has_future_deprecated = False
        for kw in keywords:
            kw_norm = normalize_keyword(kw)
            if kw_norm in deprecated_normalized:
                has_deprecated = True
                deprecated_keywords_found[kw] += 1
                provider = get_provider(kw)
                papers_deprecated_by_provider[provider].add(filepath)
            elif kw_norm in future_deprecated_normalized:
                has_future_deprecated = True

        if has_deprecated:
            papers_with_deprecated.add(filepath)
            if year:
                papers_deprecated_by_year[year].add(filepath)

        if has_future_deprecated and not has_deprecated:
            papers_with_future_deprecated.add(filepath)

    # Count unique deprecated model names found
    unique_deprecated_found = len(deprecated_keywords_found)

    out(f"\nUnique deprecated model names found in papers: {unique_deprecated_found}")
    out(f"Papers referencing at least one deprecated model: {len(papers_with_deprecated):,} / {files_with_matches:,}")

    out(f"\n--- Top Deprecated Models Found ---")
    for kw, count in deprecated_keywords_found.most_common(20):
        shutdown = DEPRECATION_DATES.get(kw, None)
        date_str = shutdown.strftime('%Y-%m-%d') if shutdown else "already shutdown"
        out(f"  {kw}: {count:,} papers (shutdown: {date_str})")

    out(f"\n--- Papers with Deprecated Models by Year ---")
    for year in sorted(papers_deprecated_by_year.keys()):
        total_yr = year_match_files.get(year, 0)
        dep_yr = len(papers_deprecated_by_year[year])
        pct = (dep_yr / total_yr * 100) if total_yr else 0
        out(f"  {year}: {dep_yr:,} / {total_yr:,} matched papers ({pct:.1f}%)")

    out(f"\n--- Papers with Deprecated Models by Provider ---")
    for provider in ['OpenAI', 'Anthropic', 'Google', 'Other']:
        count = len(papers_deprecated_by_provider.get(provider, set()))
        if count > 0:
            pct = (count / len(papers_with_deprecated) * 100) if papers_with_deprecated else 0
            out(f"  {provider}: {count:,} papers ({pct:.1f}%)")

    out(f"\n--- Future Deprecation Impact ---")
    out(f"Papers referencing models with announced future shutdown: {len(papers_with_future_deprecated):,}")
    out(f"  (These papers will become additionally affected)")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 4: Underreporting Analysis (ChatGPT)
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 4: UNDERREPORTING ANALYSIS RESULTS (ChatGPT)")
    out("=" * 80)

    chatgpt_total_files = 0
    chatgpt_files_with_matches = 0
    chatgpt_total_matches = 0
    section_totals = Counter()
    chatgpt_files_set = set()
    chatgpt_substantive = set()  # mentioned in methods, experiments or results
    chatgpt_by_year = defaultdict(int)
    chatgpt_by_year_total = defaultdict(int)

    with open(CHATGPT_SECTION, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            chatgpt_total_files += 1
            filepath = paper_by_row[int(row['Paper_Row'])]
            matches = int(row['Total Matches'])
            venue, year = extract_venue_year(filepath)

            if year:
                chatgpt_by_year_total[year] += 1

            if matches > 0:
                chatgpt_files_with_matches += 1
                chatgpt_total_matches += matches
                chatgpt_files_set.add(filepath)
                if any(int(row[f'{s}_matches']) for s in ('methods', 'experiments', 'results')):
                    chatgpt_substantive.add(filepath)

                if year:
                    chatgpt_by_year[year] += 1

                # Section breakdown
                for section in ['abstract_matches', 'acknowledgements_matches',
                                'appendix_matches', 'conclusion_matches',
                                'experiments_matches', 'introduction_matches',
                                'methods_matches', 'other_matches',
                                'references_matches', 'related_work_matches',
                                'results_matches']:
                    val = int(row.get(section, 0) or 0)
                    if val > 0:
                        section_totals[section.replace('_matches', '')] += val

    pct_chatgpt = (chatgpt_files_with_matches / chatgpt_total_files * 100) if chatgpt_total_files else 0
    out(f"\nFiles with ChatGPT mentions: {chatgpt_files_with_matches:,} / {chatgpt_total_files:,} ({pct_chatgpt:.1f}%)")
    out(f"Total ChatGPT mentions: {chatgpt_total_matches:,}")

    out("\n--- ChatGPT Mentions by Section ---")
    for section, count in section_totals.most_common():
        pct = (count / chatgpt_total_matches * 100) if chatgpt_total_matches else 0
        out(f"  {section}: {count:,} ({pct:.1f}%)")

    # How many ChatGPT papers also appear in model-specific papers?
    chatgpt_also_specific = chatgpt_files_set & set(file_keywords_map.keys())
    chatgpt_only_any = chatgpt_files_set - set(file_keywords_map.keys())
    chatgpt_only = chatgpt_substantive - set(file_keywords_map.keys())

    out(f"\n--- ChatGPT + Specific Model Overlap ---")
    out(f"ChatGPT papers that ALSO have specific model names: {len(chatgpt_also_specific):,}")
    out(f"ChatGPT papers with NO specific model named: {len(chatgpt_only_any):,}")
    out(f"  of these, in methods, experiments or results (ChatGPT-only): {len(chatgpt_only):,}")

    out(f"\n--- ChatGPT Mentions by Year ---")
    for year in sorted(chatgpt_by_year.keys()):
        total_yr = chatgpt_by_year_total.get(year, 0)
        chatgpt_yr = chatgpt_by_year.get(year, 0)
        pct = (chatgpt_yr / total_yr * 100) if total_yr else 0
        out(f"  {year}: {chatgpt_yr:,} / {total_yr:,} papers ({pct:.1f}%)")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 5: Exact Names vs Base Model Names
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 5: EXACT NAMES vs BASE MODEL NAMES")
    out("=" * 80)

    exact_norm = {normalize_keyword(m) for m in EXACT_MODELS}
    base_norm = {normalize_keyword(m) for m in BASE_MODELS}

    papers_with_exact = set()
    papers_with_base_only = set()
    papers_exact_and_base = set()
    exact_kw_counter = Counter()
    base_kw_counter = Counter()

    for filepath, keywords in file_keywords_map.items():
        has_exact = False
        has_base = False
        for kw in keywords:
            kw_norm = normalize_keyword(kw)
            if kw_norm in exact_norm:
                has_exact = True
                exact_kw_counter[kw] += 1
            elif kw_norm in base_norm:
                has_base = True
                base_kw_counter[kw] += 1

        if has_exact and has_base:
            papers_exact_and_base.add(filepath)
            papers_with_exact.add(filepath)
        elif has_exact:
            papers_with_exact.add(filepath)
        elif has_base:
            papers_with_base_only.add(filepath)

    out(f"\nPapers using exact/versioned model names: {len(papers_with_exact):,}")
    out(f"Papers using ONLY base model names (no exact version): {len(papers_with_base_only):,}")
    out(f"Papers using both exact and base names: {len(papers_exact_and_base):,}")

    # Categorize remaining papers (those with keywords but not in exact or base)
    papers_with_kw = set(file_keywords_map.keys())
    papers_neither = papers_with_kw - papers_with_exact - papers_with_base_only
    out(f"Papers with model names not in exact/base lists: {len(papers_neither):,}")
    out(f"  (These use deprecated-era model names like older codex, davinci, etc.)")

    out(f"\n--- Top Exact Model Names Found ---")
    for kw, count in exact_kw_counter.most_common(15):
        out(f"  {kw}: {count:,} papers")

    out(f"\n--- Top Base Model Names Found ---")
    for kw, count in base_kw_counter.most_common(15):
        out(f"  {kw}: {count:,} papers")

    # By year
    out(f"\n--- Exact vs Base Model Usage by Year ---")
    exact_by_year = defaultdict(int)
    base_by_year = defaultdict(int)
    for fp in papers_with_exact:
        v, y = file_venue_year.get(fp, ("UNKNOWN", None))
        if y:
            exact_by_year[y] += 1
    for fp in papers_with_base_only:
        v, y = file_venue_year.get(fp, ("UNKNOWN", None))
        if y:
            base_by_year[y] += 1

    for year in sorted(set(list(exact_by_year.keys()) + list(base_by_year.keys()))):
        exact_yr = exact_by_year.get(year, 0)
        base_yr = base_by_year.get(year, 0)
        total_yr = exact_yr + base_yr
        if total_yr > 0:
            exact_pct = (exact_yr / total_yr * 100)
            base_pct = (base_yr / total_yr * 100)
            out(f"  {year}: Exact: {exact_yr:,} ({exact_pct:.1f}%), Base-only: {base_yr:,} ({base_pct:.1f}%)")

    # Base-name-only papers: no exact name anywhere, a base name in methods, experiments or results
    section_base_names = {}
    with open(SECTION_NAMES, 'r', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            names = ', '.join(row[f'{s}_names'] for s in ('methods', 'experiments', 'results'))
            section_base_names[paper_by_row[int(row['Paper_Row'])]] = {n for n in names.split(', ') if n in BASE_MODELS}
    exact_by_norm = {normalize_keyword(m): m for m in EXACT_MODELS}

    def base_only(sections=section_base_names, exact=frozenset(EXACT_MODELS)):
        """(papers with only a base name, those without a dated version of it in a repository)"""
        before = {fp for fp in papers_with_kw - papers_with_exact if sections.get(fp)}
        after = set()
        for fp in before:
            repo = {exact_by_norm.get(normalize_keyword(k)) for k in gh_paper_keywords.get(fp, ())} & exact
            if not sections[fp] & {base_name_of(n) for n in repo}:
                after.add(fp)
        return before, after

    base_before, base_after = base_only()
    papers_base_only = base_after - papers_with_deprecated
    out(f"\n--- Base Name Only in Methods, Experiments or Results ---")
    out(f"Papers: {len(base_before):,}")
    out(f"  recovered by a dated version in a repository: {len(base_before) - len(base_after):,}")
    out(f"  left: {len(base_after):,}")
    out(f"  already counted as deprecated: {len(base_after & papers_with_deprecated):,}")
    out(f"Base-name-only papers: {len(papers_base_only):,}")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 6: Non-Reproducible Papers (Table 1)
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 6: NON-REPRODUCIBLE PAPERS (TABLE 1)")
    out("=" * 80)

    non_reproducible = papers_with_deprecated | chatgpt_only | papers_base_only
    by_year = lambda papers, year: sum(file_venue_year[fp][1] == year for fp in papers)
    out(f"\n{'Year':<6}{'Total':>8}{'Refs':>16}{'Deprecated':>12}{'ChatGPT-only':>14}{'Base-only':>11}{'Non-Repro.':>16}")
    for year in [*sorted(year_files), 'Total']:
        n = total_files if year == 'Total' else year_files[year]
        refs, dep, chat, base, total = (len(p) if year == 'Total' else by_year(p, year) for p in
                                        (papers_with_kw, papers_with_deprecated, chatgpt_only, papers_base_only, non_reproducible))
        out(f"{year:<6}{n:>8,}{f'{refs:,} ({refs/n*100:.1f}%)':>16}{dep:>12,}{chat:>14,}{base:>11,}{f'{total:,} ({total/n*100:.1f}%)':>16}")

    out(f"\n--- By Conference ---")
    for venue in sorted(venue_files):
        dep, total = (sum(file_venue_year[fp][0] == venue for fp in p) for p in (papers_with_deprecated, non_reproducible))
        out(f"  {venue}: {dep:,} deprecated, {total:,} non-reproducible ({total/venue_files[venue]*100:.1f}%)")

    out(f"\n--- Other Choices for the Total ---")
    alive = {m for m in EXACT_MODELS if normalize_keyword(m) not in deprecated_normalized}
    other = papers_with_deprecated | chatgpt_only | base_only(exact=alive)[1]
    out(f"  A deprecated version in a repository does not count as recovery: {len(other):,}")
    with open(SECTION_NAMES, 'r', encoding='utf-8') as f:
        narrow = {paper_by_row[int(r['Paper_Row'])]: {n for n in f"{r['methods_names']}, {r['experiments_names']}".split(', ') if n in BASE_MODELS}
                  for r in csv.DictReader(f)}
    other = papers_with_deprecated | chatgpt_only | base_only(sections=narrow)[1]
    out(f"  Base names in methods and experiments only, without results: {len(other):,}")
    out(f"\nPapers with an announced future shutdown that are already non-reproducible: {len(papers_with_future_deprecated & non_reproducible):,}")

    # ═══════════════════════════════════════════════════════════════════
    # SECTION 7: Census of Deprecated Models
    # ═══════════════════════════════════════════════════════════════════
    out("\n" + "=" * 80)
    out("SECTION 7: CENSUS OF DEPRECATED MODELS")
    out("=" * 80)

    with open(CENSUS_LABELS, 'r', encoding='utf-8') as f:
        pairs = list(csv.DictReader(f))
    classes = ['Methods', 'Methods and Evaluation', 'Evaluation', 'N/A']

    def census_line(name, labels):
        c = Counter(labels)
        n, sub = sum(c.values()), c['Methods'] + c['Methods and Evaluation']
        out(f"  {name}: {n:,} | " + ", ".join(f"{k} {c[k]:,} ({c[k]/n*100:.1f}%)" for k in classes) + f" | substantive {sub:,} ({sub/n*100:.1f}%)")

    # A paper with a methods label and an evaluation label in its pairs counts as both
    paper_labels = defaultdict(set)
    for r in pairs:
        paper_labels[r['Paper']].update(r['Label'].split(' and '))
    paper_class = ['Methods and Evaluation' if {'Methods', 'Evaluation'} <= p else 'Methods' if 'Methods' in p else 'Evaluation' if 'Evaluation' in p else 'N/A'
                   for p in paper_labels.values()]
    out("")
    census_line("Papers", paper_class)
    census_line("Pairs", [r['Label'] for r in pairs])
    top_names = [k for k, _ in Counter(r['Deprecated_Keyword'] for r in pairs).most_common(15)]
    for title, key, values in (("Year", lambda r: r['Year'], ['2022', '2023', '2024', '2025']),
                               ("Venue", lambda r: r['Venue'], ['aaai', 'iclr', 'icml', 'neurips']),
                               ("Provider", lambda r: get_provider(r['Deprecated_Keyword']), ['OpenAI', 'Anthropic', 'Google']),
                               ("Keyword", lambda r: r['Deprecated_Keyword'], top_names)):
        out(f"\n--- Pairs by {title} ---")
        for v in values:
            census_line(v, [r['Label'] for r in pairs if key(r) == v])

    # ═══════════════════════════════════════════════════════════════════
    # Write output
    # ═══════════════════════════════════════════════════════════════════
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(output_lines))
    print(f"\n\nResults saved to: {OUTPUT_FILE}")


if __name__ == '__main__':
    main()
