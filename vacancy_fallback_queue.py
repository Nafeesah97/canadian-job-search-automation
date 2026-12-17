"""Stage 17: build a review/search queue for inaccessible employer pages.
No network requests, no Tavily credits, no claims of verified vacancies.
Usage: python vacancy_fallback_queue.py --input data/vacancy_candidates.json --output data/fallback_queries.json
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

TERMS = ('research coordinator', 'epidemiology analyst', 'data analyst',
         'program evaluation', 'population health', 'quality improvement')

def build_queue(report):
    queue, seen = [], set()
    for error in report.get('errors', []):
        url = error.get('url', '')
        parsed = urlparse(url)
        host = (parsed.hostname or '').lower()
        if parsed.scheme != 'https' or not host:
            continue
        if error.get('http_status') not in (401, 403, 404, 429) and error.get('error_type') != 'URLError':
            continue
        if host in seen:
            continue
        seen.add(host)
        queue.append({
            'employer_domain': host,
            'failed_page': url,
            'http_status': error.get('http_status'),
            'source_status': 'INACCESSIBLE_REQUIRES_REVIEW',
            'queries': [f'site:{host} "{term}" jobs Canada' for term in TERMS],
            'verification_status': 'UNVERIFIED',
            'action': 'Use a permitted search provider within the shared credit budget; verify any result on official posting where accessible.'
        })
    return queue

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default='data/vacancy_candidates.json')
    parser.add_argument('--output', default='data/fallback_queries.json')
    args = parser.parse_args()
    report = json.loads(Path(args.input).read_text(encoding='utf-8'))
    queue = build_queue(report)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(queue, indent=2), encoding='utf-8')
    print(f'Created {len(queue)} employer fallback queue entries; Tavily calls: 0; verified vacancies: 0')

if __name__ == '__main__':
    main()
