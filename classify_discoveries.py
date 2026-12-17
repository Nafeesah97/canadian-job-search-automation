"""Classify Tavily discovery results into review queues. No live calls or claims of verification.
Usage: python classify_discoveries.py --input data/employer_discovery_candidates.json --output data/classified_discoveries.json
"""
import argparse
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

BOARDS = {'indeed.com','ziprecruiter.com','glassdoor.ca','glassdoor.com','workopolis.com','jobgether.com','linkedin.com'}
DIRECTORIES = {'ngobase.org','substack.com','muvehomes.ca'}
RELEVANCE = ('research', 'epidemiolog', 'surveillance', 'public health', 'population health',
             'data analy', 'data coordinat', 'evaluation', 'quality improvement',
             'health informatic', 'policy analyst', 'biostatistic', 'outcomes', 'decision support')
IRRELEVANT = ('fundraising officer', 'mental health nurse', 'senior project manager',
              'fund development coordinator')

def clean_url(value):
    value = html.unescape(str(value or ''))
    match = re.search(r'href=["\']([^"\']+)', value)
    if match:
        value = match.group(1)
    return value.strip()

def domain_of(url):
    host = urlparse(url).hostname or ''
    return host.lower().removeprefix('www.')

def matches_domain(domain, candidates):
    return any(domain == candidate or domain.endswith('.' + candidate) for candidate in candidates)

def classify(item):
    url = clean_url(item.get('url', ''))
    domain = domain_of(url)
    title = html.unescape(re.sub(r'<[^>]+>', '', str(item.get('title', ''))))
    snippet = html.unescape(re.sub(r'<[^>]+>', '', str(item.get('snippet', ''))))
    text = (title + ' ' + snippet).lower()
    if not domain or urlparse(url).scheme not in ('http', 'https'):
        kind = 'INVALID_URL'
    elif domain.endswith('.gov.uk') or 'enfield and haringey' in text:
        kind = 'OUT_OF_SCOPE'
    elif matches_domain(domain, BOARDS):
        kind = 'JOB_BOARD_DISCOVERY'
    elif matches_domain(domain, DIRECTORIES) or 'directory' in title.lower():
        kind = 'EMPLOYER_DISCOVERY_SOURCE'
    elif 'careers' in domain or '/jobs/' in url or 'careers' in url.lower():
        kind = 'POSSIBLE_OFFICIAL_CAREERS_PAGE'
    else:
        kind = 'OTHER_SOURCE_REVIEW'
    relevant = any(term in text for term in RELEVANCE)
    title_rejected = any(term in title.lower() for term in IRRELEVANT)
    return {'source_type': kind, 'title': title, 'url': url, 'domain': domain,
            'region_query': item.get('region_query', ''),
            'relevance_signal': relevant and not title_rejected,
            'review_status': 'UNVERIFIED', 'note': 'Source classification only; not a verified vacancy.'}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', default='data/employer_discovery_candidates.json')
    p.add_argument('--output', default='data/classified_discoveries.json')
    args = p.parse_args()
    data = json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(data, list):
        raise ValueError('Expected JSON list')
    output = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        record = classify(item)
        if record['url'] not in seen:
            output.append(record)
            seen.add(record['url'])
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding='utf-8')
    from collections import Counter
    print('Unique results:', len(output))
    print('Classification:', dict(Counter(x['source_type'] for x in output)))
    print('Verified vacancies: 0 (this script does not verify vacancies)')

if __name__ == '__main__':
    main()
