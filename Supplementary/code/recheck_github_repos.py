#!/usr/bin/env python3
"""
Recheck inaccessible GitHub repos with proper redirect handling.
Also identifies malformed URLs and categorizes issues.

Step 2 of the repository search. Input: results/Keywords.csv
"""
import os
import re
import csv
import requests
from datetime import datetime
from typing import Dict, List, Tuple
from multiprocessing import Pool, cpu_count
from pathlib import Path


# Configuration
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = str(ROOT / 'results')
KEYWORDS_CSV = os.path.join(OUTPUT_DIR, 'Keywords.csv')
TIMEOUT = 30  # Request timeout in seconds


def categorize_url_issue(url: str) -> Tuple[str, str]:
    """
    Categorize URL issues and attempt to fix if possible.

    Returns:
        Tuple of (issue_type, fixed_url or original_url)
    """
    original = url

    # Check for trailing text garbage
    trailing_patterns = [
        (r'The$', 'trailing_The'),
        (r'We$', 'trailing_We'),
        (r'the$', 'trailing_the'),
        (r'o$', 'trailing_o'),  # likely truncated
        (r'#.*$', 'has_anchor'),
    ]

    for pattern, issue in trailing_patterns:
        if re.search(pattern, url):
            fixed = re.sub(pattern, '', url)
            return (issue, fixed)

    # Check for user profile URLs (no repo name)
    # Pattern: github.com/username (no second path segment)
    profile_match = re.match(r'^https?://(?:www\.)?github\.com/([^/]+)/?$', url)
    if profile_match:
        return ('user_profile', url)

    # Check for specific file/issue/blob paths that can't be cloned
    non_clonable_patterns = [
        (r'/issues/\d+', 'issues_link'),
        (r'/blob/', 'blob_link'),
        (r'/tree/[^/]+$', 'tree_link'),  # tree without further path
        (r'/releases/', 'releases_link'),
        (r'/wiki', 'wiki_link'),
        (r'/pull/', 'pull_link'),
    ]

    for pattern, issue in non_clonable_patterns:
        if re.search(pattern, url):
            # Try to extract base repo URL
            base_match = re.match(r'^(https?://(?:www\.)?github\.com/[^/]+/[^/]+)', url)
            if base_match:
                return (issue, base_match.group(1))
            return (issue, url)

    return ('unknown', url)


def check_repo_accessibility(url: str) -> Dict:
    """
    Check if a GitHub repo is accessible, following redirects.

    Returns:
        Dict with accessibility info
    """
    result = {
        'original_url': url,
        'final_url': url,
        'accessible': False,
        'redirected': False,
        'status_code': None,
        'error': None
    }

    try:
        # Use HEAD request first (faster)
        response = requests.head(
            url,
            allow_redirects=True,
            timeout=TIMEOUT,
            headers={'User-Agent': 'Mozilla/5.0 (compatible; research bot)'}
        )

        result['status_code'] = response.status_code
        result['final_url'] = response.url

        if response.url != url:
            result['redirected'] = True

        if response.status_code == 200:
            result['accessible'] = True
        elif response.status_code == 404:
            result['error'] = 'not_found'
        elif response.status_code == 403:
            result['error'] = 'forbidden'
        elif response.status_code == 401:
            result['error'] = 'auth_required'
        else:
            result['error'] = f'status_{response.status_code}'

    except requests.exceptions.Timeout:
        result['error'] = 'timeout'
    except requests.exceptions.ConnectionError:
        result['error'] = 'connection_error'
    except Exception as e:
        result['error'] = str(e)[:100]

    return result


def process_url(args: Tuple[str, str, str]) -> Dict:
    """Process a single URL."""
    paper_name, github_link, original_accessibility = args

    # First categorize the URL
    issue_type, fixed_url = categorize_url_issue(github_link)

    # Check accessibility of fixed URL
    if fixed_url != github_link:
        check_result = check_repo_accessibility(fixed_url)
        check_result['issue_type'] = issue_type
        check_result['was_fixed'] = True
        check_result['original_url'] = github_link
    else:
        check_result = check_repo_accessibility(github_link)
        check_result['issue_type'] = issue_type
        check_result['was_fixed'] = False

    check_result['paper_name'] = paper_name
    check_result['original_accessibility'] = original_accessibility

    return check_result


def main():
    print("=" * 80)
    print("GITHUB REPO ACCESSIBILITY RECHECK")
    print("=" * 80)
    print()

    # Load inaccessible repos from Keywords.csv
    print("Loading inaccessible repos...")
    inaccessible = []

    with open(KEYWORDS_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row['accessibility'] == 'False':
                inaccessible.append((
                    row['paper_name'],
                    row['github_link'],
                    row['accessibility']
                ))

    print(f"Found {len(inaccessible)} inaccessible repos to recheck")
    print()

    # First, analyze URL patterns without making requests
    print("Analyzing URL patterns...")
    url_issues = {}
    for _, url, _ in inaccessible:
        issue_type, _ = categorize_url_issue(url)
        url_issues[issue_type] = url_issues.get(issue_type, 0) + 1

    print("\nURL Issue Categories:")
    for issue, count in sorted(url_issues.items(), key=lambda x: -x[1]):
        print(f"  {issue}: {count}")
    print()

    # Now check accessibility with redirect handling
    print("Checking accessibility with redirect handling...")
    print("(This may take a while...)")
    print()

    results = []
    total = len(inaccessible)

    # Process in batches with multiprocessing
    num_workers = min(20, cpu_count())  # Limit to avoid rate limiting
    with Pool(processes=num_workers) as pool:
        for i, result in enumerate(pool.imap_unordered(process_url, inaccessible, chunksize=10), 1):
            results.append(result)
            if i % 100 == 0 or i == total:
                print(f"  Progress: {i}/{total} ({100*i//total}%)")

    print()

    # Analyze results
    newly_accessible = [r for r in results if r['accessible']]
    still_inaccessible = [r for r in results if not r['accessible']]
    redirected = [r for r in results if r['redirected']]
    fixed_and_accessible = [r for r in results if r['was_fixed'] and r['accessible']]

    print("=" * 80)
    print("RESULTS SUMMARY")
    print("=" * 80)
    print(f"Total rechecked: {len(results)}")
    print(f"Now accessible: {len(newly_accessible)}")
    print(f"  - Via redirect: {len([r for r in newly_accessible if r['redirected']])}")
    print(f"  - Via URL fix: {len(fixed_and_accessible)}")
    print(f"Still inaccessible: {len(still_inaccessible)}")
    print()

    # Error breakdown
    error_counts = {}
    for r in still_inaccessible:
        err = r.get('error', 'unknown')
        error_counts[err] = error_counts.get(err, 0) + 1

    print("Inaccessible Error Types:")
    for err, count in sorted(error_counts.items(), key=lambda x: -x[1]):
        print(f"  {err}: {count}")
    print()

    # Save results
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # Save newly accessible repos
    accessible_file = os.path.join(OUTPUT_DIR, f'newly_accessible_repos_{timestamp}.csv')
    with open(accessible_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'final_url', 'redirected', 'issue_type', 'was_fixed'])
        for r in newly_accessible:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['final_url'],
                r['redirected'],
                r['issue_type'],
                r['was_fixed']
            ])
    print(f"Newly accessible repos saved to: {accessible_file}")

    # Save fixable URLs (malformed but potentially fixable)
    fixable_file = os.path.join(OUTPUT_DIR, f'fixable_urls_{timestamp}.csv')
    fixable = [r for r in results if r['issue_type'] not in ('unknown', 'user_profile')]
    with open(fixable_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'issue_type', 'suggested_fix', 'now_accessible'])
        for r in fixable:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['issue_type'],
                r['final_url'] if r['was_fixed'] else '',
                r['accessible']
            ])
    print(f"Fixable URLs saved to: {fixable_file}")

    # Save all results
    all_results_file = os.path.join(OUTPUT_DIR, f'recheck_all_results_{timestamp}.csv')
    with open(all_results_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'final_url', 'accessible', 'redirected',
                        'status_code', 'error', 'issue_type', 'was_fixed'])
        for r in results:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['final_url'],
                r['accessible'],
                r['redirected'],
                r['status_code'],
                r['error'],
                r['issue_type'],
                r['was_fixed']
            ])
    print(f"All results saved to: {all_results_file}")


if __name__ == "__main__":
    main()
