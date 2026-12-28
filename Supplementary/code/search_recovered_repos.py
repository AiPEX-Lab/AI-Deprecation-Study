#!/usr/bin/env python3
"""
Clone and search newly accessible GitHub repos for keywords.
Excludes standalone o1/o3 but includes them when part of larger model names.

Step 4 of the repository search. Input: the results of the two recheck scripts.
"""
import os
import csv
import glob
import re
import subprocess
import shutil
import tempfile
import time
import gc
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Set, Tuple, Optional
import chardet


# Configuration
GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', '')
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = str(ROOT / 'results')
CLONE_DIR = os.path.join(tempfile.gettempdir(), 'github_clones_recovered')
NAME_LIST = ROOT / 'keywords' / 'model_names_294.csv'
CLONE_TIMEOUT = 600  # 10 minutes
BATCH_SIZE = 5

# Keywords to exclude as standalone (but include if part of larger name)
EXCLUDE_STANDALONE = {'o1', 'o3', 'o4'}

# Valid suffixes for o1/o3 (these make them valid model names)
VALID_O1_O3_PATTERNS = [
    r'o1[\-_]?preview',
    r'o1[\-_]?mini',
    r'o1[\-_]?pro',
    r'o1[\-_]?20\d{6}',
    r'o3[\-_]?mini',
    r'o3[\-_]?pro',
    r'o3[\-_]?20\d{6}',
    r'o4[\-_]?mini',
]


def latest(pattern):
    """Newest result file of an earlier step, or the pattern itself if there is none."""
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, pattern)))
    return files[-1] if files else os.path.join(OUTPUT_DIR, pattern)


def load_keywords():
    """The 257 names used for the repository search."""
    with open(NAME_LIST, 'r', encoding='utf-8') as f:
        return [r['name'] for r in csv.DictReader(f) if r['in_repository_search'] == 'yes']


def load_newly_accessible_repos() -> List[Dict]:
    """Load all newly accessible repos from both recheck files."""
    repos = []
    seen_urls = set()

    for filepath in [latest('newly_accessible_repos_*.csv'), latest('auth_newly_accessible_*.csv')]:
        if not os.path.exists(filepath):
            print(f"Warning: {filepath} not found")
            continue

        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Get the final URL (after redirect/fix)
                url = row.get('final_url') or row.get('new_final_url') or row.get('original_url')
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    repos.append({
                        'paper_name': row.get('paper_name', ''),
                        'original_url': row.get('original_url', url),
                        'clone_url': url
                    })

    return repos


def is_text_file(file_path: Path) -> bool:
    """Check if a file is a text file."""
    if file_path.suffix.lower() == '.pdf':
        return False

    binary_extensions = {
        '.exe', '.dll', '.so', '.dylib', '.bin', '.dat',
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.ico', '.svg',
        '.mp3', '.mp4', '.avi', '.mov', '.wav',
        '.zip', '.tar', '.gz', '.bz2', '.7z', '.rar',
        '.pyc', '.pyo', '.class', '.o', '.obj',
        '.woff', '.woff2', '.ttf', '.eot',
        '.pkl', '.pickle', '.npy', '.npz',
    }

    if file_path.suffix.lower() in binary_extensions:
        return False

    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(8192)
            if not chunk:
                return False
            if b'\x00' in chunk:
                return False
            result = chardet.detect(chunk)
            if result['encoding'] is None:
                return False
            return True
    except Exception:
        return False


def read_text_file(file_path: Path) -> Optional[str]:
    """Read text content from a file."""
    try:
        with open(file_path, 'rb') as f:
            raw_data = f.read()
            result = chardet.detect(raw_data)
            encoding = result['encoding'] or 'utf-8'

        with open(file_path, 'r', encoding=encoding, errors='ignore') as f:
            return f.read()
    except Exception:
        return None


def is_valid_o1_o3_match(text: str, match_start: int, keyword: str) -> bool:
    """
    Check if an o1/o3/o4 match is part of a valid model name.
    Returns True if it's a valid model name (like o1-preview), False if standalone.
    """
    # Get context around the match
    start = max(0, match_start - 5)
    end = min(len(text), match_start + len(keyword) + 20)
    context = text[start:end].lower()

    # Check if it matches any valid pattern
    for pattern in VALID_O1_O3_PATTERNS:
        if re.search(pattern, context):
            return True

    return False


def find_keywords_in_text(text: str, keywords: List[str]) -> Set[str]:
    """
    Find keywords in text, with special handling for o1/o3/o4.
    """
    text_lower = text.lower()
    matched = set()

    for keyword in keywords:
        kw_lower = keyword.lower()

        # Special handling for o1, o3, o4
        if kw_lower in EXCLUDE_STANDALONE:
            # Only match if part of a larger model name
            pattern = r'\b' + re.escape(kw_lower) + r'\b'
            for match in re.finditer(pattern, text_lower):
                if is_valid_o1_o3_match(text_lower, match.start(), kw_lower):
                    matched.add(keyword)
                    break
        else:
            # Normal matching
            if kw_lower in text_lower:
                matched.add(keyword)

    # Remove keywords that are substrings of other matched keywords
    longest_matches = set()
    for kw in matched:
        is_substring = False
        for other_kw in matched:
            if kw != other_kw and kw.lower() in other_kw.lower():
                is_substring = True
                break
        if not is_substring:
            longest_matches.add(kw)

    return longest_matches


def clone_repository(url: str, clone_path: Path) -> bool:
    """Clone a GitHub repository."""
    env = os.environ.copy()
    env['GIT_ASKPASS'] = 'echo'
    env['GIT_TERMINAL_PROMPT'] = '0'

    # Use token for authentication if available
    if GITHUB_TOKEN:
        if url.startswith('https://github.com/'):
            url = url.replace('https://github.com/', f'https://{GITHUB_TOKEN}@github.com/')

    try:
        result = subprocess.run(
            ['git', 'clone', '--depth', '1', url, str(clone_path)],
            timeout=CLONE_TIMEOUT,
            capture_output=True,
            env=env,
            text=True
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    except Exception:
        return False


def search_repository(clone_path: Path, keywords: List[str]) -> Tuple[int, int, str]:
    """Search repository for keywords."""
    all_matched_keywords = set()

    for file_path in clone_path.rglob('*'):
        if file_path.is_file():
            if any(part.startswith('.') for part in file_path.parts):
                continue
            if not is_text_file(file_path):
                continue

            content = read_text_file(file_path)
            if content:
                matched = find_keywords_in_text(content, keywords)
                all_matched_keywords.update(matched)

    # Count total occurrences
    total_occurrences = 0
    if all_matched_keywords:
        for file_path in clone_path.rglob('*'):
            if file_path.is_file():
                if any(part.startswith('.') for part in file_path.parts):
                    continue
                if not is_text_file(file_path):
                    continue
                content = read_text_file(file_path)
                if content:
                    text_lower = content.lower()
                    for kw in all_matched_keywords:
                        total_occurrences += text_lower.count(kw.lower())

    unique_count = len(all_matched_keywords)
    matched_keywords_str = ','.join(sorted(all_matched_keywords))

    return unique_count, total_occurrences, matched_keywords_str


def process_repo(repo: Dict, keywords: List[str], clone_base: Path, idx: int) -> Dict:
    """Process a single repository."""
    result = {
        'paper_name': repo['paper_name'],
        'original_url': repo['original_url'],
        'clone_url': repo['clone_url'],
        'cloned': False,
        'keywords_found_count': 0,
        'total_keyword_occurrences': 0,
        'exact_keywords_found': '',
        'has_keywords': False
    }

    clone_path = clone_base / f"repo_{idx}"

    try:
        # Clone
        cloned = clone_repository(repo['clone_url'], clone_path)
        result['cloned'] = cloned

        if not cloned:
            return result

        # Search
        unique_count, total_count, matched_keywords = search_repository(clone_path, keywords)

        result['keywords_found_count'] = unique_count
        result['total_keyword_occurrences'] = total_count
        result['exact_keywords_found'] = matched_keywords
        result['has_keywords'] = unique_count > 0

    except Exception as e:
        result['error'] = str(e)[:100]

    finally:
        # Cleanup
        if clone_path.exists():
            try:
                shutil.rmtree(clone_path)
            except Exception:
                pass

    return result


def process_single_repo_wrapper(args):
    """Wrapper for multiprocessing."""
    repo, keywords, clone_base, idx = args
    return process_repo(repo, keywords, clone_base, idx)


def process_batch(batch_args: List[Tuple], keywords: List[str]) -> List[Dict]:
    """Process a batch of repos using multiprocessing."""
    from multiprocessing import Pool

    results = []
    with Pool(processes=len(batch_args)) as pool:
        try:
            batch_results = pool.map(process_single_repo_wrapper, batch_args)
            results.extend(batch_results)
        except Exception as e:
            print(f"Error in batch: {e}")

    return results


def main():
    print("=" * 80)
    print("SEARCH RECOVERED GITHUB REPOS FOR KEYWORDS")
    print("(Excluding standalone o1/o3/o4)")
    print("=" * 80)
    print()

    if GITHUB_TOKEN:
        print("Using a GitHub token")
    else:
        print("Warning: No GitHub token set")
    print()

    # Load keywords
    print("Loading keywords...")
    keywords = load_keywords()
    print(f"Loaded {len(keywords)} keywords")
    print()

    # Load repos
    print("Loading newly accessible repos...")
    repos = load_newly_accessible_repos()
    print(f"Found {len(repos)} repos to process")
    print()

    if not repos:
        print("No repos to process!")
        return

    # Create clone directory
    clone_base = Path(CLONE_DIR)
    os.makedirs(clone_base, exist_ok=True)

    # Process repos in batches of BATCH_SIZE
    print(f"Processing repos in batches of {BATCH_SIZE}...")
    print()

    results = []
    total = len(repos)
    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_num in range(total_batches):
        start_idx = batch_num * BATCH_SIZE
        end_idx = min(start_idx + BATCH_SIZE, total)
        batch_repos = repos[start_idx:end_idx]

        # Prepare batch arguments
        batch_args = [
            (repo, keywords, clone_base, start_idx + i)
            for i, repo in enumerate(batch_repos)
        ]

        print(f"  Batch {batch_num + 1}/{total_batches} (repos {start_idx + 1}-{end_idx})...")

        # Process batch
        batch_results = process_batch(batch_args, keywords)
        results.extend(batch_results)

        # Progress update
        cloned_count = sum(1 for r in results if r['cloned'])
        with_keywords = sum(1 for r in results if r['has_keywords'])
        print(f"    Progress: {end_idx}/{total} ({100*end_idx//total}%) - Cloned: {cloned_count}, With keywords: {with_keywords}")

        # Garbage collection after each batch
        gc.collect()

    print()

    # Summary
    cloned_count = sum(1 for r in results if r['cloned'])
    with_keywords = sum(1 for r in results if r['has_keywords'])
    total_matches = sum(r['total_keyword_occurrences'] for r in results)

    print("=" * 80)
    print("RESULTS SUMMARY")
    print("=" * 80)
    print(f"Total repos processed: {len(results)}")
    print(f"Successfully cloned: {cloned_count}")
    print(f"Repos with keywords: {with_keywords}")
    print(f"Total keyword occurrences: {total_matches}")
    print()

    # Keyword frequency
    keyword_counts = {}
    for r in results:
        if r['exact_keywords_found']:
            for kw in r['exact_keywords_found'].split(','):
                kw = kw.strip()
                if kw:
                    keyword_counts[kw] = keyword_counts.get(kw, 0) + 1

    if keyword_counts:
        print("Top 20 Keywords Found:")
        for kw, count in sorted(keyword_counts.items(), key=lambda x: -x[1])[:20]:
            print(f"  {kw}: {count}")
        print()

    # Save results
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    output_file = os.path.join(OUTPUT_DIR, f'recovered_repos_keywords_{timestamp}.csv')
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            'paper_name', 'original_url', 'clone_url', 'cloned',
            'keywords_found_count', 'total_keyword_occurrences',
            'exact_keywords_found', 'has_keywords'
        ])
        for r in results:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['clone_url'],
                r['cloned'],
                r['keywords_found_count'],
                r['total_keyword_occurrences'],
                r['exact_keywords_found'],
                r['has_keywords']
            ])

    print(f"Results saved to: {output_file}")

    # Cleanup
    print("\nCleaning up...")
    try:
        if clone_base.exists():
            shutil.rmtree(clone_base)
    except Exception as e:
        print(f"Warning: Could not clean up: {e}")

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    main()
