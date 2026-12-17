"""Offline, read-only verification task queue from unverified vacancy leads.
Does not verify employer identity or open status. No network or Tavily credits.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse

TERMS = ('research', 'epidemiology', 'analyst', 'evaluation', 'data', 'quality', 'policy', 'coordinator')

def queue(leads):
    groups = {}
    for lead in leads:
        if not isinstance(lead, dict) or lead.get('status') == 'CLOSED':
            continue
        title = str(lead.get('title') or '').strip()
        if not title:
            continue
        employer = lead.get('employer')
        employer = str(employer).strip() if employer else None
        # Group title+known employer, or title+origin if employer unknown.
        origin = str(lead.get('origin_search_url') or lead.get('discovery_url') or '')
        key = (re.sub(r'\W+', ' ', title).strip().lower(), (employer or origin).lower())
        group = groups.setdefault(key, {'title': title, 'employer': employer,
            'status': 'AWAITING_OFFICIAL_VERIFICATION', 'source_urls': [],
            'official_posting_url': None, 'verified_open': False,
            'requirements_checked': False, 'eligibility_checked': False})
        url = lead.get('discovery_url')
        if isinstance(url, str) and url not in group['source_urls']:
            group['source_urls'].append(url)
    tasks = list(groups.values())
    for task in tasks:
        title = task['title'].lower()
        task['priority'] = 'HIGH' if any(t in title for t in TERMS) else 'NORMAL'
        task['next_action'] = 'Find individual official posting, confirm employer and open status, then assess requirements'
    return sorted(tasks, key=lambda t: (t['priority'] != 'HIGH', t['title'].lower()))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input', default='data/individual_vacancy_leads.json')
    p.add_argument('--output', default='data/verification_queue.json')
    args=p.parse_args()
    leads=json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(leads, list): raise ValueError('Expected list')
    tasks=queue(leads)
    out=Path(args.output);out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tasks, indent=2, ensure_ascii=False)+'\n',encoding='utf-8')
    print('Verification tasks:',len(tasks),'| verified open: 0 | Tavily credits: 0')

if __name__=='__main__': main()
