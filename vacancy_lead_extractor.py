"""Extract conservative vacancy leads from Tavily result records, offline.
Usage: python vacancy_lead_extractor.py --input data/employer_discovery_candidates.json --output data/vacancy_leads.json
Never assigns APPLY or VERIFIED_OPEN. Explicit closure on individual employer result is CLOSED.
"""
import argparse
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

CLOSED = re.compile(r'(?:this position has been closed|applications? (?:are|is) closed|posting (?:is|has been) closed|no longer accepting applications)', re.I)
JOB_TERMS = re.compile(r'\b(research|analyst|coordinator|epidemiolog|evaluation|data|population health|quality improvement|policy)\b', re.I)
BOARD_HOSTS = ('indeed.com','workopolis.com','ziprecruiter.com','linkedin.com','glassdoor.ca','jooble.org')

def clean_url(value):
    value = html.unescape(str(value or ''))
    match = re.search(r'href=["\']([^"\']+)', value)
    return (match.group(1) if match else value).strip()

def normalize_title(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', str(value or '')))).strip()

def extract(records):
    leads, seen = [], set()
    for record in records:
        if not isinstance(record, dict):
            continue
        url = clean_url(record.get('url'))
        host = (urlparse(url).hostname or '').lower().removeprefix('www.')
        if not host or urlparse(url).scheme not in ('http','https'):
            continue
        title = normalize_title(record.get('title'))
        snippet = normalize_title(record.get('snippet'))
        # A listing page can mention many jobs. Do not assign its text to a single vacancy.
        is_board = any(host == h or host.endswith('.'+h) for h in BOARD_HOSTS)
        is_specific = not is_board and ('/jobs/' in url or '/job/' in url) and bool(JOB_TERMS.search(title))
        closed = bool(CLOSED.search(snippet)) if is_specific else False
        if not is_specific:
            # Store as a source lead only, not a purported individual job.
            category = 'SOURCE_TO_REVIEW'
            status = 'UNVERIFIED'
        else:
            category = 'POSSIBLE_INDIVIDUAL_VACANCY'
            status = 'CLOSED' if closed else 'UNVERIFIED'
        key = url.lower().rstrip('/')
        if key in seen:
            continue
        seen.add(key)
        leads.append({'source_url':url,'source_title':title,'region_query':record.get('region_query',''),
                      'lead_type':category,'vacancy_status':status,
                      'recommendation':'DO_NOT_RECOMMEND' if closed else 'NOT_ASSESSED',
                      'reason':'Explicit closed notice in employer-result snippet' if closed else 'Requires individual official vacancy verification',
                      'source_excerpt':snippet[:1400]})
    return leads

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',default='data/employer_discovery_candidates.json')
    parser.add_argument('--output',default='data/vacancy_leads.json')
    args=parser.parse_args()
    records=json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(records,list):
        raise ValueError('Expected JSON list')
    leads=extract(records)
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(leads,indent=2,ensure_ascii=False),encoding='utf-8')
    from collections import Counter
    print('Source/possible vacancy leads:',len(leads),'| statuses:',dict(Counter(x['vacancy_status'] for x in leads)))
    print('Verified open vacancies: 0; no APPLY recommendations generated.')

if __name__=='__main__':
    main()
