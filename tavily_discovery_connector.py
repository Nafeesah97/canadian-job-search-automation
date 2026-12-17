"""Read-only Tavily discovery prototype. Requires persistent state across runs.

Run: python tavily_discovery_connector.py --config config/job_sources.json --state data/tavily_usage.json
No employer is considered verified by this program.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

API_URL = 'https://api.tavily.com/search'
REGIONS = [
    ('Alberta', 'Edmonton local charities health research employers careers'),
    ('Manitoba', 'Winnipeg regional nonprofit health data research employers careers'),
    ('Saskatchewan', 'Saskatoon Regina community health research employers careers'),
    ('Ontario', 'Ontario local nonprofit population health evaluation employers careers'),
    ('British Columbia', 'BC community health research analytics employers careers'),
    ('Other Canada', 'Canada Atlantic Quebec territories health research nonprofit careers'),
]

def read_json(path, default):
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

def write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_suffix(p.suffix + '.tmp')
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    temp.replace(p)

def search(key, query, depth):
    payload = json.dumps({'query': query, 'search_depth': depth, 'max_results': 10,
                          'include_answer': False, 'include_raw_content': False}).encode()
    req = Request(API_URL, data=payload, headers={'Authorization': 'Bearer ' + key,
                 'Content-Type': 'application/json'}, method='POST')
    with urlopen(req, timeout=35) as response:
        return json.load(response)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='config/job_sources.json')
    parser.add_argument('--state', default='data/tavily_usage.json')
    parser.add_argument('--output', default='data/employer_discovery_candidates.json')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    config = read_json(args.config, {})
    limits = config.get('tavily', {})
    daily = int(limits.get('daily_search_limit', 40))
    monthly = int(limits.get('monthly_credit_limit', 1200))
    depth = limits.get('search_depth', 'basic')
    if depth not in ('basic', 'advanced') or daily < 0 or monthly < 0:
        raise ValueError('Invalid Tavily configuration')
    cost = 2 if depth == 'advanced' else 1
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    month = today[:7]
    state = read_json(args.state, {'day': today, 'day_requests': 0, 'month': month, 'month_credits': 0})
    if state.get('month') != month:
        state.update(month=month, month_credits=0)
    if state.get('day') != today:
        state.update(day=today, day_requests=0)
    remaining_requests = max(0, daily - int(state['day_requests']))
    remaining_credits = max(0, monthly - int(state['month_credits']))
    budget = min(remaining_requests, remaining_credits // cost)
    print(f'Date UTC: {today}; budget for this run: {budget} requests; search depth: {depth}')
    if args.dry_run:
        print('DRY RUN: no API calls or state changes. Sample planned queries:')
        for region, terms in REGIONS[:budget]:
            print(region + ': ' + terms)
        return
    key = os.environ.get('TAVILY_API_KEY')
    if not key:
        raise SystemExit('Missing TAVILY_API_KEY environment variable')
    previous = read_json(args.output, [])
    if not isinstance(previous, list):
        raise ValueError('Candidate output must be a JSON list')
    seen = {item.get('url') for item in previous if isinstance(item, dict)}
    # This starter batch runs at most six focused searches, not forty.
    for region, terms in REGIONS[:budget]:
        try:
            response = search(key, terms, depth)
        except (HTTPError, URLError, TimeoutError) as error:
            print(f'Search failed for {region}: {type(error).__name__}; stopped; check usage dashboard')
            break
        # Count each completed request conservatively. This is a local estimate,
        # not a billing-authoritative total; reconcile against provider dashboard.
        state['day_requests'] += 1
        state['month_credits'] += cost
        write_json(args.state, state)
        for result in response.get('results', []):
            url = result.get('url')
            if not url or url in seen:
                continue
            seen.add(url)
            previous.append({'region_query': region, 'title': result.get('title', ''),
                             'url': url, 'snippet': result.get('content', ''),
                             'discovered_utc': today, 'status': 'UNVERIFIED_SEARCH_RESULT'})
        write_json(args.output, previous)
    print(f'Candidate search results stored: {len(previous)} (not verified employers or vacancies)')
    print('IMPORTANT: Persist state and output outside ephemeral GitHub runner storage before scheduling.')

if __name__ == '__main__':
    main()
