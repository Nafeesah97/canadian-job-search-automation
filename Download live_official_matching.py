"""Stage 30B: bounded Tavily candidate discovery; NEVER verifies a job open.
Requires Stage 30A JSON. Defaults to dry run. Python standard library only.
"""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

API = 'https://api.tavily.com/search'

def valid_url(url):
    if not isinstance(url, str):
        return False
    p = urlparse(url)
    return p.scheme == 'https' and bool(p.netloc)

def search(query, token):
    payload = json.dumps({'query': query, 'search_depth': 'basic',
                          'max_results': 5, 'include_answer': False,
                          'include_raw_content': False, 'auto_parameters': False}).encode()
    req = Request(API, data=payload, headers={'Authorization': 'Bearer ' + token,
                  'Content-Type': 'application/json'}, method='POST')
    with urlopen(req, timeout=35) as response:
        data = json.load(response)
    return [{'title': str(x.get('title') or ''), 'url': x.get('url'),
             'snippet': str(x.get('content') or '')[:1200]}
            for x in data.get('results', []) if valid_url(x.get('url'))]

def run(tasks, live=False, token='', max_searches=3, search_fn=search):
    output = []
    attempts = 0
    for task in tasks:
        if not isinstance(task, dict):
            continue
        record = {'task_id': task.get('task_id'), 'title': task.get('title'),
                  'employer': task.get('employer'), 'status': 'AWAITING_OFFICIAL_VERIFICATION',
                  'verified_open': False, 'official_posting_url': None,
                  'search_results': [], 'search_state': 'NOT_RUN'}
        queries = task.get('search_queries') or []
        if live and attempts < max_searches and queries:
            # One query per task in first pass to conserve budget.
            attempts += 1  # Count attempted calls conservatively, including failures.
            try:
                record['search_results'] = search_fn(str(queries[0]), token)
                record['search_state'] = 'SEARCHED_UNVERIFIED'
            except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
                record['search_state'] = 'ERROR_REVIEW_REQUIRED'
                record['error_type'] = type(exc).__name__
        output.append(record)
    return output, attempts

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', default='data/official_matching_tasks.json')
    p.add_argument('--output', default='data/live_matching_candidates.json')
    p.add_argument('--live', action='store_true')
    p.add_argument('--max-searches', type=int, default=3)
    args = p.parse_args()
    if not 0 <= args.max_searches <= 3:
        p.error('--max-searches must be between 0 and 3 for this test')
    token = os.environ.get('TAVILY_API_KEY', '')
    if args.live and not token:
        p.error('TAVILY_API_KEY secret required for live searches')
    tasks = json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(tasks, list):
        p.error('Input must be a JSON array')
    output, attempts = run(tasks, args.live, token, args.max_searches)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'mode': 'live' if args.live else 'dry_run',
        'attempted_basic_searches': attempts, 'credit_upper_bound_for_this_run': attempts,
        'warning': 'Candidates only. No official employer or open status confirmed.',
        'tasks': output}, indent=2) + '\n', encoding='utf-8')
    print(f'Matching tasks: {len(output)} | attempted basic searches: {attempts} | verified open: 0')

if __name__ == '__main__':
    main()
