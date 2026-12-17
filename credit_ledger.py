"""Shared conservative Tavily credit reservation ledger. No API requests.
All search components must reserve BEFORE making requests and use the same ledger.
GitHub Actions must persist data/tavily_ledger.json between runs.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('America/Edmonton')

def reserve(config, ledger, requested, cost=1, now=None):
    if requested < 0 or cost not in (1, 2):
        raise ValueError('Invalid request or credit cost')
    now = now or dt.datetime.now(ZONE)
    day, month = now.strftime('%Y-%m-%d'), now.strftime('%Y-%m')
    settings = config['tavily']
    daily = int(settings['daily_search_limit'])
    monthly = int(settings['monthly_credit_limit'])
    if daily < 0 or monthly < 0:
        raise ValueError('Negative limit')
    if ledger.get('month') != month:
        ledger = {'month': month, 'month_reserved': 0, 'day': day, 'day_reserved': 0}
    elif ledger.get('day') != day:
        ledger['day'], ledger['day_reserved'] = day, 0
    # Daily limit interpreted as credits, not number of API calls.
    remaining = min(daily - ledger['day_reserved'], monthly - ledger['month_reserved'])
    approved = min(requested, max(0, remaining // cost))
    ledger['day_reserved'] += approved * cost
    ledger['month_reserved'] += approved * cost
    return ledger, approved

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--config', default='config/job_sources.json')
    p.add_argument('--ledger', default='data/tavily_ledger.json')
    p.add_argument('--requests', type=int, default=1)
    p.add_argument('--cost', type=int, choices=[1,2], default=1)
    p.add_argument('--dry-run', action='store_true')
    args = p.parse_args()
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    path = Path(args.ledger)
    ledger = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    updated, approved = reserve(config, ledger, args.requests, args.cost)
    if not args.dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(updated, indent=2) + '\n', encoding='utf-8')
        temp.replace(path)
    print(f'Approved requests: {approved}; daily reserved: {updated["day_reserved"]}; monthly reserved: {updated["month_reserved"]}')
    print('Reservation only. Does not perform search or reconcile provider billing.')

if __name__ == '__main__':
    main()
