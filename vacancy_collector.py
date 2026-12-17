"""Read-only starter vacancy collector: extract JobPosting JSON-LD from candidate pages.
No site is assumed official, and no vacancy is declared verified open.
Usage: python vacancy_collector.py --input data/classified_discoveries.json --output data/vacancy_candidates.json --max-pages 3
"""
import argparse
import datetime as dt
import html
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

class StructuredData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.capture = False
        self.parts = []
        self.blocks = []
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type', '').lower() == 'application/ld+json':
            self.capture = True
            self.parts = []
    def handle_data(self, data):
        if self.capture:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == 'script' and self.capture:
            self.blocks.append(''.join(self.parts))
            self.capture = False

def walk(obj):
    if isinstance(obj, list):
        for entry in obj:
            yield from walk(entry)
    elif isinstance(obj, dict):
        types = obj.get('@type', [])
        if isinstance(types, str):
            types = [types]
        if any(str(t).split('/')[-1].lower() == 'jobposting' for t in types):
            yield obj
        for value in obj.values():
            if isinstance(value, (list, dict)):
                yield from walk(value)

def text(value):
    if isinstance(value, str):
        return html.unescape(value).strip()
    return ''

def extract(page, source_url):
    parser = StructuredData()
    parser.feed(page)
    jobs = []
    for block in parser.blocks:
        try:
            payload = json.loads(block)
        except json.JSONDecodeError:
            continue
        for item in walk(payload):
            org = item.get('hiringOrganization', {})
            org_name = org.get('name', '') if isinstance(org, dict) else ''
            loc = item.get('jobLocation', {})
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            address = loc.get('address', {}) if isinstance(loc, dict) else {}
            if not isinstance(address, dict):
                address = {}
            url = text(item.get('url')) or source_url
            jobs.append({'title': text(item.get('title')), 'employer': text(org_name),
                         'location': ', '.join(str(address.get(k)) for k in ('addressLocality','addressRegion','addressCountry') if address.get(k)),
                         'posting_date': text(item.get('datePosted')),
                         'closing_date': text(item.get('validThrough')),
                         'employment_type': item.get('employmentType', ''),
                         'url': url, 'source_url': source_url,
                         'verification_status': 'UNVERIFIED',
                         'eligibility_status': 'NOT_ASSESSED'})
    return jobs

def collect(inputs, max_pages, fetch):
    records, checked, errors = [], 0, []
    seen = set()
    for item in inputs:
        if item.get('source_type') != 'POSSIBLE_OFFICIAL_CAREERS_PAGE':
            continue
        url = item.get('url', '')
        parsed = urlparse(url)
        if parsed.scheme != 'https' or not parsed.hostname:
            continue
        if checked >= max_pages:
            break
        checked += 1
        try:
            content = fetch(url)
            for job in extract(content, url):
                identity = (job['employer'].lower(), job['title'].lower(), job['url'])
                if identity not in seen:
                    seen.add(identity)
                    records.append(job)
        except HTTPError as exc:
            code = exc.code
            errors.append({'url': url, 'error_type': 'HTTPError', 'http_status': code,
                           'follow_up': 'CHECK_OFFICIAL_PORTAL_OR_PERMITTED_FEED',
                           'retry_policy': 'NO_AUTOMATIC_RETRY' if code in (401, 403, 404, 429) else 'REVIEW_BEFORE_RETRY'})
        except (URLError, TimeoutError, ValueError, UnicodeError) as exc:
            errors.append({'url': url, 'error_type': type(exc).__name__,
                           'follow_up': 'MANUAL_REVIEW_OR_PERMITTED_ALTERNATIVE'})
    return {'checked_pages': checked, 'errors': errors, 'vacancies': records,
            'note': 'Candidates only. No live-open, employer identity, or eligibility verification performed. Failed pages require alternative permitted sources.'}

def fetch_page(url):
    request = Request(url, headers={'User-Agent': 'CanadianJobResearchPrototype/0.1 (read-only)'})
    with urlopen(request, timeout=20) as response:
        if 'text/html' not in response.headers.get('Content-Type', ''):
            raise ValueError('Not an HTML page')
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError('Page too large')
        return data.decode('utf-8', errors='replace')

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', default='data/classified_discoveries.json')
    p.add_argument('--output', default='data/vacancy_candidates.json')
    p.add_argument('--max-pages', type=int, default=3)
    args = p.parse_args()
    if not 0 <= args.max_pages <= 10:
        p.error('--max-pages must be 0..10')
    inputs = json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(inputs, list):
        raise ValueError('Expected list of classified discoveries')
    result = collect(inputs, args.max_pages, fetch_page)
    result['checked_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Pages checked:', result['checked_pages'], '| candidates:', len(result['vacancies']), '| errors:', len(result['errors']))
    print('No vacancies are verified by this collector.')

if __name__ == '__main__':
    main()
