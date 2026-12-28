#!/usr/bin/env python3
"""
GitHub Repository Keyword Search Script
Processes GitHub repositories in batches of 5, searching for specific keywords.

Step 1 of the repository search. Input: results/GithubRepos.csv with the columns filename and github_links
(not included). Output: results/Keywords.csv
"""

import os
import csv
import re
import subprocess
import shutil
import tempfile
import time
from pathlib import Path
from multiprocessing import Pool
from typing import List, Dict, Set, Tuple, Optional
import chardet
import gc

# Configuration
ROOT = Path(__file__).resolve().parents[1]
INPUT_CSV = str(ROOT / 'results' / 'GithubRepos.csv')
OUTPUT_CSV = str(ROOT / 'results' / 'Keywords.csv')
LOG_CSV = str(ROOT / 'results' / 'download_log.csv')
CLONE_DIR = os.path.join(tempfile.gettempdir(), 'github_clones')
NAME_LIST = ROOT / 'keywords' / 'model_names_294.csv'
CLONE_TIMEOUT = 600  # 10 minutes in seconds
BATCH_SIZE = 5

# Global keywords list (loaded once)
KEYWORDS = []


def load_keywords():
    """Load keywords from the name list."""
    global KEYWORDS
    with open(NAME_LIST, 'r', encoding='utf-8') as f:
        KEYWORDS = [r['name'] for r in csv.DictReader(f) if r['in_repository_search'] == 'yes']
    print(f"Loaded {len(KEYWORDS)} keywords")


def extract_venue_year(filename: str) -> Tuple[str, str]:
    """Extract venue and year from filename."""
    # Venue is first word before first underscore
    parts = filename.split('_')
    venue = parts[0] if parts else "UNKNOWN"
    
    # Year is first 4-digit number
    year_match = re.search(r'\b(19|20)\d{2}\b', filename)
    year = year_match.group(0) if year_match else "UNKNOWN"
    
    return venue, year


def clean_url(url: str) -> str:
    """Clean and validate GitHub URL."""
    url = url.strip()
    
    # Remove common trailing garbage
    # Remove everything after common file extensions or text fragments
    patterns_to_remove = [
        r'\.We$',
        r'\.we$',
        r'\.The$',
        r'\.the$',
        r'\.$',  # trailing dot
    ]
    
    for pattern in patterns_to_remove:
        url = re.sub(pattern, '', url)
    
    # Remove trailing slashes
    url = url.rstrip('/')
    
    return url


def parse_github_urls(github_links: str) -> List[str]:
    """Parse GitHub URLs from the github_links field."""
    if not github_links or github_links.strip().lower() == 'none':
        return []
    
    # Split by comma and clean each URL
    urls = []
    for url in github_links.split(','):
        url = clean_url(url)
        if url and 'github.com' in url.lower():
            urls.append(url)
    
    return urls


def is_text_file(file_path: Path) -> bool:
    """Check if a file is a text file (not binary or PDF)."""
    # Skip PDFs explicitly
    if file_path.suffix.lower() == '.pdf':
        return False
    
    # Skip common binary extensions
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
    
    # Try to read first 8KB to detect binary
    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(8192)
            if not chunk:
                return False
            
            # Check for null bytes (strong indicator of binary)
            if b'\x00' in chunk:
                return False
            
            # Try to detect encoding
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
    except Exception as e:
        return None


def find_longest_matches(text: str, keywords: List[str]) -> Set[str]:
    """
    Find longest matching keywords in text.
    If both 'gpt-4' and 'gpt-4o-mini' match, only return 'gpt-4o-mini'.
    """
    text_lower = text.lower()
    matched = set()
    
    # Find all keywords that match
    for keyword in keywords:
        if keyword.lower() in text_lower:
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


def count_keyword_occurrences(text: str, keywords: Set[str]) -> int:
    """Count total occurrences of all keywords in text."""
    text_lower = text.lower()
    total_count = 0
    
    for keyword in keywords:
        total_count += text_lower.count(keyword.lower())
    
    return total_count


def clone_repository(url: str, clone_path: Path) -> bool:
    """
    Clone a GitHub repository with timeout and no password prompt.
    Returns True if successful, False otherwise.
    Raises TimeoutError if clone times out (should be skipped, not logged).
    """
    # Set environment to prevent password prompts
    env = os.environ.copy()
    env['GIT_ASKPASS'] = 'echo'
    env['GIT_TERMINAL_PROMPT'] = '0'
    
    try:
        # Run git clone with timeout
        result = subprocess.run(
            ['git', 'clone', '--depth', '1', url, str(clone_path)],
            timeout=CLONE_TIMEOUT,
            capture_output=True,
            env=env,
            text=True
        )
        
        if result.returncode == 0:
            return True
        else:
            # Check if it's an authentication error
            error_msg = result.stderr.lower()
            if any(x in error_msg for x in ['authentication', 'permission denied', 'could not read']):
                return False
            return False
            
    except subprocess.TimeoutExpired:
        # Timeout should be skipped, not logged
        raise TimeoutError(f"Clone timeout for {url}")
    except Exception as e:
        return False


def search_repository(clone_path: Path, keywords: List[str]) -> Tuple[int, int, str]:
    """
    Search repository for keywords.
    Returns: (unique_count, total_count, matched_keywords_string)
    """
    all_matched_keywords = set()
    
    # Walk through all files in the repository
    for file_path in clone_path.rglob('*'):
        if file_path.is_file():
            # Skip hidden directories and files
            if any(part.startswith('.') for part in file_path.parts):
                continue
            
            # Check if it's a text file
            if not is_text_file(file_path):
                continue
            
            # Read file content
            content = read_text_file(file_path)
            if content:
                # Find longest matching keywords
                matched = find_longest_matches(content, keywords)
                all_matched_keywords.update(matched)
    
    # Count total occurrences of the matched keywords
    total_occurrences = 0
    if all_matched_keywords:
        # Re-scan files to count occurrences
        for file_path in clone_path.rglob('*'):
            if file_path.is_file():
                if any(part.startswith('.') for part in file_path.parts):
                    continue
                if not is_text_file(file_path):
                    continue
                content = read_text_file(file_path)
                if content:
                    total_occurrences += count_keyword_occurrences(content, all_matched_keywords)
    
    unique_count = len(all_matched_keywords)
    matched_keywords_str = ','.join(sorted(all_matched_keywords))
    
    return unique_count, total_occurrences, matched_keywords_str


def process_single_url(args: Tuple[int, str, str, str]) -> Dict:
    """
    Process a single GitHub URL.
    Returns a dictionary with results.
    """
    row_index, paper_name, github_url, unique_id = args
    
    venue, year = extract_venue_year(paper_name)
    
    result = {
        'paper_name': paper_name,
        'venue': venue,
        'year': year,
        'github_link': github_url,
        'accessibility': False,
        'keywords_found_count': 0,
        'total_keyword_occurrences': 0,
        'exact_keywords_found': '',
        'has_keywords': False,
        'row_index': row_index,
        'status': 'failed'
    }
    
    clone_path = Path(CLONE_DIR) / unique_id
    
    try:
        # Clone repository
        print(f"  Cloning {github_url}...")
        accessible = clone_repository(github_url, clone_path)
        
        if not accessible:
            result['status'] = 'completed'
            return result
        
        result['accessibility'] = True
        
        # Search for keywords
        print(f"  Searching {github_url}...")
        unique_count, total_count, matched_keywords = search_repository(clone_path, KEYWORDS)
        
        result['keywords_found_count'] = unique_count
        result['total_keyword_occurrences'] = total_count
        result['exact_keywords_found'] = matched_keywords
        result['has_keywords'] = unique_count > 0
        result['status'] = 'completed'
        
        print(f"  ✓ Completed {github_url}: {unique_count} unique keywords, {total_count} total occurrences")
        
    except TimeoutError as e:
        # Timeout should be skipped (not logged)
        print(f"  ⏱ Timeout for {github_url} - will be skipped")
        result['status'] = 'timeout'
        raise  # Re-raise to be caught in batch processing
        
    except Exception as e:
        print(f"  ✗ Error processing {github_url}: {e}")
        result['status'] = 'failed'
        
    finally:
        # Clean up cloned repository
        if clone_path.exists():
            try:
                shutil.rmtree(clone_path)
            except Exception as e:
                print(f"  Warning: Failed to delete {clone_path}: {e}")
    
    return result


def load_processed_urls(log_file: str) -> Set[Tuple[int, str]]:
    """Load already processed URLs from log file."""
    processed = set()
    
    if not os.path.exists(log_file):
        return processed
    
    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                row_index = int(row['row_index'])
                github_link = row['github_link']
                processed.add((row_index, github_link))
    except Exception as e:
        print(f"Warning: Could not read log file: {e}")
    
    return processed


def write_log_entries(log_file: str, entries: List[Dict]):
    """Write entries to log file."""
    file_exists = os.path.exists(log_file)
    
    with open(log_file, 'a', encoding='utf-8', newline='') as f:
        fieldnames = ['row_index', 'paper_name', 'github_link', 'status']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        
        if not file_exists:
            writer.writeheader()
        
        for entry in entries:
            writer.writerow({
                'row_index': entry['row_index'],
                'paper_name': entry['paper_name'],
                'github_link': entry['github_link'],
                'status': entry['status']
            })


def write_output_entries(output_file: str, entries: List[Dict]):
    """Write entries to output CSV file."""
    file_exists = os.path.exists(output_file)
    
    with open(output_file, 'a', encoding='utf-8', newline='') as f:
        fieldnames = [
            'paper_name', 'venue', 'year', 'github_link', 'accessibility',
            'keywords_found_count', 'total_keyword_occurrences',
            'exact_keywords_found', 'has_keywords'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        
        if not file_exists:
            writer.writeheader()
        
        for entry in entries:
            writer.writerow({
                'paper_name': entry['paper_name'],
                'venue': entry['venue'],
                'year': entry['year'],
                'github_link': entry['github_link'],
                'accessibility': entry['accessibility'],
                'keywords_found_count': entry['keywords_found_count'],
                'total_keyword_occurrences': entry['total_keyword_occurrences'],
                'exact_keywords_found': entry['exact_keywords_found'],
                'has_keywords': entry['has_keywords']
            })


def process_batch(batch_args: List[Tuple]) -> List[Dict]:
    """Process a batch of URLs using multiprocessing."""
    print(f"\n{'='*60}")
    print(f"Processing batch of {len(batch_args)} URLs")
    print(f"{'='*60}")
    
    results = []
    
    # Use multiprocessing pool
    with Pool(processes=len(batch_args)) as pool:
        try:
            # Map processes to batch
            batch_results = pool.map(process_single_url, batch_args)
            
            # Filter out timeouts
            for result in batch_results:
                if result['status'] != 'timeout':
                    results.append(result)
                    
        except Exception as e:
            print(f"Error in batch processing: {e}")
    
    return results


def main():
    """Main processing function."""
    print("GitHub Repository Keyword Search")
    print("=" * 60)
    
    # Load keywords
    print("\n1. Loading keywords...")
    load_keywords()
    
    # Create clone directory
    print("\n2. Setting up clone directory...")
    os.makedirs(CLONE_DIR, exist_ok=True)
    
    # Load processed URLs
    print("\n3. Loading processing log...")
    processed_urls = load_processed_urls(LOG_CSV)
    print(f"   Found {len(processed_urls)} already processed URLs")
    
    # Load input CSV
    print("\n4. Loading input CSV...")
    url_tasks = []
    
    with open(INPUT_CSV, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row_index, row in enumerate(reader):
            paper_name = row['filename']
            github_links = row['github_links']
            
            # Parse URLs
            urls = parse_github_urls(github_links)
            
            for url in urls:
                # Skip if already processed
                if (row_index, url) in processed_urls:
                    continue
                
                # Create unique ID for clone directory
                unique_id = f"repo_{row_index}_{len(url_tasks)}"
                
                url_tasks.append((row_index, paper_name, url, unique_id))
    
    print(f"   Total URLs to process: {len(url_tasks)}")
    
    if len(url_tasks) == 0:
        print("\n✓ All URLs have been processed!")
        return
    
    # Process in batches
    print(f"\n5. Processing URLs in batches of {BATCH_SIZE}...")
    
    total_batches = (len(url_tasks) + BATCH_SIZE - 1) // BATCH_SIZE
    
    for batch_num in range(total_batches):
        start_idx = batch_num * BATCH_SIZE
        end_idx = min(start_idx + BATCH_SIZE, len(url_tasks))
        batch = url_tasks[start_idx:end_idx]
        
        print(f"\n--- Batch {batch_num + 1}/{total_batches} ---")
        
        # Process batch
        results = process_batch(batch)
        
        # Write results
        if results:
            print(f"\nWriting {len(results)} results to output files...")
            write_output_entries(OUTPUT_CSV, results)
            write_log_entries(LOG_CSV, results)
        
        # Force garbage collection
        gc.collect()
        
        print(f"✓ Batch {batch_num + 1} completed")
    
    # Final cleanup
    print("\n6. Final cleanup...")
    try:
        if os.path.exists(CLONE_DIR):
            shutil.rmtree(CLONE_DIR)
            os.makedirs(CLONE_DIR, exist_ok=True)
    except Exception as e:
        print(f"Warning: Could not clean up clone directory: {e}")
    
    print("\n" + "=" * 60)
    print("✓ All processing completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()