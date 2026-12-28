#!/usr/bin/env python3
"""
Retry cloning repos that had subdirectory URLs by extracting the base repo URL.
E.g., github.com/owner/repo/tree/main/examples -> github.com/owner/repo

Step 5 of the repository search. Input: the results of search_recovered_repos.py.
"""
import os
import re
import csv
import gc
import glob
import subprocess
import shutil
import tempfile
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Set, Tuple
from collections import defaultdict

# Configuration
GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', '')
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = str(ROOT / 'results')
NAME_LIST = ROOT / 'keywords' / 'model_names_294.csv'
CLONE_DIR = os.path.join(tempfile.gettempdir(), 'github_repos_retry')
CLONE_TIMEOUT = 600  # 10 minutes
BATCH_SIZE = 5

# Keywords to exclude standalone (o1, o3, o4)
EXCLUDE_STANDALONE = {'o1', 'o3', 'o4'}
VALID_O1_O3_PATTERNS = [
    r'o1[\-_]?preview', r'o1[\-_]?mini', r'o1[\-_]?pro', r'o1[\-_]?20\d{6}',
    r'o3[\-_]?mini', r'o3[\-_]?pro', r'o3[\-_]?20\d{6}', r'o4[\-_]?mini',
]


def extract_base_repo_url(url: str) -> str:
    """
    Extract the base repository URL from a subdirectory URL.
    E.g., github.com/owner/repo/tree/main/examples -> github.com/owner/repo
    """
    # Pattern to match github.com/owner/repo with optional path components
    match = re.match(r'(https://github\.com/[^/]+/[^/]+)', url)
    if match:
        return match.group(1)
    return None


def latest(pattern):
    """Newest result file of an earlier step, or the pattern itself if there is none."""
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, pattern)))
    return files[-1] if files else os.path.join(OUTPUT_DIR, pattern)


def load_keywords():
    """The 257 names used for the repository search."""
    with open(NAME_LIST, 'r', encoding='utf-8') as f:
        return [r['name'] for r in csv.DictReader(f) if r['in_repository_search'] == 'yes']


def is_valid_keyword_match(keyword: str, text: str) -> bool:
    """Check if keyword match is valid (handles o1/o3/o4 filtering)."""
    keyword_lower = keyword.lower()

    if keyword_lower in EXCLUDE_STANDALONE:
        # Check if it's part of a valid pattern
        for pattern in VALID_O1_O3_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    return True


def is_text_file(filepath: Path) -> bool:
    """Check if file is likely a text file."""
    text_extensions = {
        '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.h', '.hpp',
        '.cs', '.go', '.rs', '.rb', '.php', '.swift', '.kt', '.scala', '.r',
        '.md', '.txt', '.rst', '.json', '.yaml', '.yml', '.toml', '.xml',
        '.html', '.css', '.scss', '.less', '.sh', '.bash', '.zsh', '.fish',
        '.sql', '.graphql', '.proto', '.ini', '.cfg', '.conf', '.env',
        '.ipynb', '.vue', '.svelte', '.astro', '.mdx'
    }
    return filepath.suffix.lower() in text_extensions


def search_file_for_keywords(filepath: Path, keywords: List[str]) -> Dict[str, int]:
    """Search a single file for keywords."""
    matches = defaultdict(int)

    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
            content_lower = content.lower()

            for keyword in keywords:
                keyword_lower = keyword.lower()
                count = content_lower.count(keyword_lower)

                if count > 0 and is_valid_keyword_match(keyword, content):
                    matches[keyword] += count
    except Exception:
        pass

    return matches


def search_repo_for_keywords(repo_path: Path, keywords: List[str]) -> Dict[str, int]:
    """Search all text files in a repo for keywords."""
    all_matches = defaultdict(int)

    for filepath in repo_path.rglob('*'):
        if filepath.is_file() and is_text_file(filepath):
            # Skip very large files
            try:
                if filepath.stat().st_size > 10 * 1024 * 1024:  # 10MB
                    continue
            except:
                continue

            matches = search_file_for_keywords(filepath, keywords)
            for kw, count in matches.items():
                all_matches[kw] += count

    return all_matches


def clone_repo(url: str, dest: Path) -> bool:
    """Clone a repository."""
    clone_url = url
    if GITHUB_TOKEN:
        clone_url = url.replace('https://github.com/', f'https://{GITHUB_TOKEN}@github.com/')

    try:
        result = subprocess.run(
            ['git', 'clone', '--depth', '1', clone_url, str(dest)],
            capture_output=True,
            timeout=CLONE_TIMEOUT,
            text=True
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    except Exception:
        return False


def process_repo(repo_info: Tuple, keywords: List[str], clone_base: Path, idx: int) -> Dict:
    """Process a single repository."""
    paper_name, original_url, base_url = repo_info

    result = {
        'paper_name': paper_name,
        'original_url': original_url,
        'base_url': base_url,
        'cloned': False,
        'keywords_found': {},
        'total_keyword_occurrences': 0,
        'has_keywords': False
    }

    clone_path = clone_base / f"repo_{idx}"

    try:
        # Clone the repo
        if clone_repo(base_url, clone_path):
            result['cloned'] = True

            # Search for keywords
            matches = search_repo_for_keywords(clone_path, keywords)

            if matches:
                result['keywords_found'] = dict(matches)
                result['total_keyword_occurrences'] = sum(matches.values())
                result['has_keywords'] = True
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
    print("RETRY SUBDIRECTORY REPOS - EXTRACT BASE URLs")
    print("=" * 80)
    print()

    if GITHUB_TOKEN:
        print("Using a GitHub token")
    else:
        print("WARNING: No GitHub token set")
    print()

    # Load previous results
    print("Loading previous results...")
    failed_subdir_repos = []
    already_cloned_urls = set()

    with open(latest('recovered_repos_keywords_*.csv'), 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            clone_url = row['clone_url']
            cloned = row['cloned'] == 'True'

            if cloned:
                already_cloned_urls.add(clone_url)
            else:
                # Check if it's a subdirectory URL
                if '/tree/' in clone_url or '/blob/' in clone_url or '/releases' in clone_url:
                    base_url = extract_base_repo_url(clone_url)
                    if base_url and base_url not in already_cloned_urls:
                        failed_subdir_repos.append({
                            'paper_name': row['paper_name'],
                            'original_url': row['original_url'],
                            'clone_url': clone_url,
                            'base_url': base_url
                        })

    print(f"Found {len(failed_subdir_repos)} subdirectory URLs that failed cloning")
    print(f"Already cloned {len(already_cloned_urls)} repos")
    print()

    # Deduplicate by base URL
    seen_base_urls = set()
    unique_repos = []

    for repo in failed_subdir_repos:
        base_url = repo['base_url']
        if base_url not in seen_base_urls and base_url not in already_cloned_urls:
            seen_base_urls.add(base_url)
            unique_repos.append((repo['paper_name'], repo['original_url'], base_url))

    print(f"Unique base URLs to retry: {len(unique_repos)}")
    print()

    if not unique_repos:
        print("No repos to process!")
        return

    # Load keywords
    keywords = load_keywords()
    print(f"Loaded {len(keywords)} keywords")
    print()

    # Create clone directory
    clone_base = Path(CLONE_DIR)
    os.makedirs(clone_base, exist_ok=True)

    # Process repos in batches
    print(f"Processing repos in batches of {BATCH_SIZE}...")
    print()

    results = []
    total = len(unique_repos)
    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_num in range(total_batches):
        start_idx = batch_num * BATCH_SIZE
        end_idx = min(start_idx + BATCH_SIZE, total)
        batch_repos = unique_repos[start_idx:end_idx]

        batch_args = [
            (repo, keywords, clone_base, start_idx + i)
            for i, repo in enumerate(batch_repos)
        ]

        print(f"  Batch {batch_num + 1}/{total_batches} (repos {start_idx + 1}-{end_idx})...")

        batch_results = process_batch(batch_args, keywords)
        results.extend(batch_results)

        cloned_count = sum(1 for r in results if r['cloned'])
        with_keywords = sum(1 for r in results if r['has_keywords'])
        print(f"    Progress: {end_idx}/{total} ({100*end_idx//total}%) - Cloned: {cloned_count}, With keywords: {with_keywords}")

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

    # Keyword stats
    keyword_counts = defaultdict(int)
    for r in results:
        if r['has_keywords']:
            for kw in r['keywords_found']:
                keyword_counts[kw] += 1

    print("Top 20 Keywords Found:")
    for kw, count in sorted(keyword_counts.items(), key=lambda x: -x[1])[:20]:
        print(f"  {kw}: {count}")
    print()

    # Save results
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    output_file = os.path.join(OUTPUT_DIR, f'retry_subdir_repos_keywords_{timestamp}.csv')
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'base_url', 'cloned',
                        'keywords_found_count', 'total_keyword_occurrences',
                        'exact_keywords_found', 'has_keywords'])
        for r in results:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['base_url'],
                r['cloned'],
                len(r['keywords_found']),
                r['total_keyword_occurrences'],
                ','.join(r['keywords_found'].keys()) if r['keywords_found'] else '',
                r['has_keywords']
            ])

    print(f"Results saved to: {output_file}")

    # Cleanup
    print()
    print("Cleaning up...")
    try:
        shutil.rmtree(clone_base)
    except:
        pass

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    main()
