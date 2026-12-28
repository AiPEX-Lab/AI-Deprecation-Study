#!/usr/bin/env python3
"""
Combine GitHub keyword search results:
1. Start with original Keywords.csv
2. Update with new cloning results (Feb 12 files)
3. Filter standalone o1/o3/o4 from keywords
4. Output final combined CSV

Step 6 of the repository search. data/github_repository_keywords.csv is this output without 66 rows from a
conference outside this study, and with the column Paper_Row added.
"""
import os
import re
import csv
import glob
from datetime import datetime
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = str(ROOT / 'results')

def latest(pattern):
    """Newest result file of an earlier step, or the pattern itself if there is none."""
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, pattern)))
    return files[-1] if files else os.path.join(OUTPUT_DIR, pattern)


# Input files
ORIGINAL_CSV = os.path.join(OUTPUT_DIR, 'Keywords.csv')
RECOVERED_REPOS_CSV = latest('recovered_repos_keywords_*.csv')
RETRY_SUBDIR_CSV = latest('retry_subdir_repos_keywords_*.csv')

# Standalone keywords to exclude (but keep if part of larger model name)
EXCLUDE_STANDALONE = {'o1', 'o3', 'o4'}

# Valid patterns that make o1/o3/o4 acceptable
VALID_PATTERNS = [
    r'^o1[_-]',  # o1-preview, o1_mini, etc.
    r'^o3[_-]',  # o3-mini, o3_pro, etc.
    r'^o4[_-]',  # o4-mini, etc.
    r'[_-]o1$',  # something-o1
    r'[_-]o3$',  # something-o3
    r'[_-]o4$',  # something-o4
]


def is_valid_keyword(kw: str) -> bool:
    """Check if keyword is valid (not standalone o1/o3/o4)."""
    kw_lower = kw.lower().strip()

    # If it's exactly o1, o3, or o4, it's invalid
    if kw_lower in EXCLUDE_STANDALONE:
        return False

    # Otherwise it's valid (includes o1-preview, o3-mini, etc.)
    return True


def filter_keywords(keywords_str: str) -> tuple:
    """
    Filter out standalone o1/o3/o4 from keyword string.
    Returns (filtered_str, filtered_count, has_keywords)
    """
    if not keywords_str:
        return ('', 0, False)

    keywords = [k.strip() for k in keywords_str.split(',') if k.strip()]
    filtered = [k for k in keywords if is_valid_keyword(k)]

    filtered_str = ','.join(filtered)
    return (filtered_str, len(filtered), len(filtered) > 0)


def load_new_results():
    """Load new cloning results from Feb 12 files."""
    new_data = {}

    # Load recovered repos results
    if os.path.exists(RECOVERED_REPOS_CSV):
        with open(RECOVERED_REPOS_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                paper_name = row['paper_name']
                if row['cloned'] == 'True':
                    new_data[paper_name] = {
                        'cloned': True,
                        'keywords_found_count': int(row['keywords_found_count']),
                        'total_keyword_occurrences': int(row['total_keyword_occurrences']),
                        'exact_keywords_found': row['exact_keywords_found'],
                        'has_keywords': row['has_keywords'] == 'True',
                        'source': 'recovered_repos'
                    }
        print(f"Loaded {len(new_data)} cloned repos from recovered_repos")

    # Load retry subdir results
    retry_count = 0
    if os.path.exists(RETRY_SUBDIR_CSV):
        with open(RETRY_SUBDIR_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                paper_name = row['paper_name']
                if row['cloned'] == 'True' and paper_name not in new_data:
                    new_data[paper_name] = {
                        'cloned': True,
                        'keywords_found_count': int(row['keywords_found_count']),
                        'total_keyword_occurrences': int(row['total_keyword_occurrences']),
                        'exact_keywords_found': row['exact_keywords_found'],
                        'has_keywords': row['has_keywords'] == 'True',
                        'source': 'retry_subdir'
                    }
                    retry_count += 1
        print(f"Loaded {retry_count} additional cloned repos from retry_subdir")

    return new_data


def main():
    print("=" * 80)
    print("COMBINE GITHUB KEYWORD SEARCH RESULTS")
    print("=" * 80)
    print()

    # Load new cloning results
    print("Loading new cloning results...")
    new_data = load_new_results()
    print(f"Total new cloning data: {len(new_data)} papers")
    print()

    # Process original CSV
    print("Processing original Keywords.csv...")

    stats = {
        'total_rows': 0,
        'updated_from_new': 0,
        'filtered_keywords': 0,
        'rows_with_keywords_before': 0,
        'rows_with_keywords_after': 0,
        'accessibility_updated': 0,
    }

    keyword_counts = Counter()
    output_rows = []

    with open(ORIGINAL_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames

        for row in reader:
            stats['total_rows'] += 1
            paper_name = row['paper_name']

            # Check if we have new data for this paper
            if paper_name in new_data:
                new_info = new_data[paper_name]
                stats['updated_from_new'] += 1

                # Update accessibility if it was False before
                if row['accessibility'] == 'False':
                    row['accessibility'] = 'True'
                    stats['accessibility_updated'] += 1

                # Update keyword data from actual cloning
                row['keywords_found_count'] = str(new_info['keywords_found_count'])
                row['total_keyword_occurrences'] = str(new_info['total_keyword_occurrences'])
                row['exact_keywords_found'] = new_info['exact_keywords_found']
                row['has_keywords'] = str(new_info['has_keywords'])

            # Track keywords before filtering
            if row['exact_keywords_found']:
                stats['rows_with_keywords_before'] += 1

            # Filter standalone o1/o3/o4
            filtered_kw, filtered_count, has_kw = filter_keywords(row['exact_keywords_found'])

            if filtered_kw != row['exact_keywords_found']:
                stats['filtered_keywords'] += 1

            row['exact_keywords_found'] = filtered_kw
            row['keywords_found_count'] = str(filtered_count)
            row['has_keywords'] = str(has_kw)

            if has_kw:
                stats['rows_with_keywords_after'] += 1
                for kw in filtered_kw.split(','):
                    kw = kw.strip()
                    if kw:
                        keyword_counts[kw] += 1

            output_rows.append(row)

    print(f"Processed {stats['total_rows']} rows")
    print()

    # Save output
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = os.path.join(OUTPUT_DIR, f'github_keywords_combined_{timestamp}.csv')

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)

    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total rows: {stats['total_rows']:,}")
    print(f"Updated from new cloning data: {stats['updated_from_new']:,}")
    print(f"Accessibility status updated: {stats['accessibility_updated']:,}")
    print(f"Rows with filtered keywords: {stats['filtered_keywords']:,}")
    print(f"Rows with keywords (before filter): {stats['rows_with_keywords_before']:,}")
    print(f"Rows with keywords (after filter): {stats['rows_with_keywords_after']:,}")
    print()

    print("Top 30 Keywords (after filtering):")
    for kw, count in keyword_counts.most_common(30):
        print(f"  {kw}: {count}")
    print()

    print(f"Output saved to: {output_file}")
    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    main()
