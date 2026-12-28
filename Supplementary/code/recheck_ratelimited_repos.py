#!/usr/bin/env python3
"""
Recheck rate-limited GitHub repos with authentication.

Step 3 of the repository search. Input: the results of recheck_github_repos.py.
Needs the environment variable GITHUB_TOKEN.
"""
import os
import csv
import glob
import time
import requests
from datetime import datetime
from typing import Dict, List, Tuple
from pathlib import Path


# Configuration
GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', '')
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = str(ROOT / 'results')
TIMEOUT = 30
DELAY_BETWEEN_REQUESTS = 0.1  # 100ms delay to be nice to GitHub


def latest(pattern):
    """Newest result file of an earlier step, or the pattern itself if there is none."""
    files = sorted(glob.glob(os.path.join(OUTPUT_DIR, pattern)))
    return files[-1] if files else os.path.join(OUTPUT_DIR, pattern)


def check_repo_accessibility(args: Tuple[str, str, str]) -> Dict:
    """
    Check if a GitHub repo is accessible using authenticated requests.
    """
    paper_name, original_url, final_url = args

    result = {
        'paper_name': paper_name,
        'original_url': original_url,
        'final_url': final_url,
        'accessible': False,
        'redirected': False,
        'status_code': None,
        'error': None,
        'new_final_url': final_url
    }

    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; research bot)',
        'Accept': 'application/vnd.github.v3+json'
    }

    if GITHUB_TOKEN:
        headers['Authorization'] = f'token {GITHUB_TOKEN}'

    try:
        # Small delay to avoid hammering
        time.sleep(DELAY_BETWEEN_REQUESTS)

        response = requests.head(
            final_url,
            allow_redirects=True,
            timeout=TIMEOUT,
            headers=headers
        )

        result['status_code'] = response.status_code
        result['new_final_url'] = response.url

        if response.url != final_url:
            result['redirected'] = True

        if response.status_code == 200:
            result['accessible'] = True
        elif response.status_code == 404:
            result['error'] = 'not_found'
        elif response.status_code == 403:
            result['error'] = 'forbidden'
        elif response.status_code == 401:
            result['error'] = 'auth_required'
        elif response.status_code == 429:
            result['error'] = 'rate_limited'
        else:
            result['error'] = f'status_{response.status_code}'

    except requests.exceptions.Timeout:
        result['error'] = 'timeout'
    except requests.exceptions.ConnectionError:
        result['error'] = 'connection_error'
    except Exception as e:
        result['error'] = str(e)[:100]

    return result


def main():
    print("=" * 80)
    print("GITHUB REPO RECHECK (WITH AUTHENTICATION)")
    print("=" * 80)
    print()

    if not GITHUB_TOKEN:
        print("ERROR: GITHUB_TOKEN environment variable not set")
        return

    print("Using a GitHub token")
    print()

    # Load rate-limited repos from previous recheck
    print("Loading rate-limited repos...")
    rate_limited = []

    with open(latest('recheck_all_results_*.csv'), 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row['error'] == 'status_429':
                rate_limited.append((
                    row['paper_name'],
                    row['original_url'],
                    row['final_url']
                ))

    print(f"Found {len(rate_limited)} rate-limited repos to recheck")
    print()

    # Check repos sequentially (to avoid rate limiting even with auth)
    print("Checking repos with authentication...")
    print("(Using sequential requests to avoid rate limiting)")
    print()

    results = []
    total = len(rate_limited)

    for i, args in enumerate(rate_limited, 1):
        result = check_repo_accessibility(args)
        results.append(result)

        if i % 100 == 0 or i == total:
            accessible_so_far = sum(1 for r in results if r['accessible'])
            print(f"  Progress: {i}/{total} ({100*i//total}%) - {accessible_so_far} accessible so far")

    print()

    # Analyze results
    newly_accessible = [r for r in results if r['accessible']]
    still_inaccessible = [r for r in results if not r['accessible']]
    redirected = [r for r in newly_accessible if r['redirected']]

    print("=" * 80)
    print("RESULTS SUMMARY")
    print("=" * 80)
    print(f"Total rechecked: {len(results)}")
    print(f"Now accessible: {len(newly_accessible)}")
    print(f"  - Via redirect: {len(redirected)}")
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

    # Save newly accessible
    accessible_file = os.path.join(OUTPUT_DIR, f'auth_newly_accessible_{timestamp}.csv')
    with open(accessible_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'final_url', 'new_final_url', 'redirected'])
        for r in newly_accessible:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['final_url'],
                r['new_final_url'],
                r['redirected']
            ])
    print(f"Newly accessible repos saved to: {accessible_file}")

    # Save all results
    all_file = os.path.join(OUTPUT_DIR, f'auth_recheck_all_{timestamp}.csv')
    with open(all_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['paper_name', 'original_url', 'final_url', 'accessible',
                        'status_code', 'error', 'new_final_url', 'redirected'])
        for r in results:
            writer.writerow([
                r['paper_name'],
                r['original_url'],
                r['final_url'],
                r['accessible'],
                r['status_code'],
                r['error'],
                r['new_final_url'],
                r['redirected']
            ])
    print(f"All results saved to: {all_file}")


if __name__ == "__main__":
    main()
