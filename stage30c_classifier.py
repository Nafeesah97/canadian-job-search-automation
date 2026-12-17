"""Stage 30C: offline classifier for Stage 30B Tavily results.
Candidate employer is never treated as verified. No network or API credits.
"""
import argparse
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

CLOSED = re.compile(r'\b(no longer accepting applications|applications? (?:are )?closed|position (?:has been )?filled|deadline to apply|closing on)\b', re.I)
EXPLICIT_CLOSED = re.compile(r'\b(no longer accepting applications|applications? (?:are )?closed|position (?:has been )?filled)\b', re.I)
AGGREGATORS = ('linkedin.com', 'talent.com', 'indeed.com', 'ziprecruiter.com', 'glassdoor.', 'afptoronto.org')
GENERIC = re.compile(r'/jobs/?$|/jobs/[^/]*-jobs|/job/[^/]*-jobs|/marketreport/|/rapportmarche/|/career-resources/|/Job/[^/]*-jobs|/q-[^/]*-jobs', re.I)
INDIVIDUAL = re.compile(r'/jobs/view/[^/]+|/view\?|/job/[^/]+|/jobs/[^/]+-\d+/?$', re.I)

def normalize_url(value):
    if not isinstance(value, str):
        return None
    s = html.unescape(value).strip()
    m = re.search(r'<a\s+[^>]*href\s*=\s*["\']([^"\']+)', s, re.I)
    if m:
        s = html.unescape(m.group(1))
    p = urlparse(s)
    if p.scheme not in ('http', 'https') or not p.hostname:
        return None
    host = p.hostname.lower()
    # Preserve meaningful query params (e.g. talent.com ?id=...), drop trackers.
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(('utm_', 'fbclid', 'gclid'))])
    return urlunparse((p.scheme.lower(), host + ((':' + str(p.port)) if p.port else ''), p.path.rstrip('/') or '/', '', query, ''))

def employer_candidate(title, snippet):
    # Only strong labelled patterns. Do not infer employer from a bare job title.
    patterns = [r'\b([A-Za-z][\w &.\'-]{2,70})\s+hiring\s+',
                r'\b(?:Employer|Organization|Company)\s*:\s*([^\n|]{3,70})',
                r'\b(?:VACANCY:|#)\s*Prospect Research Analyst[^\n]*']
    for pat in patterns[:2]:
        m = re.search(pat, title + '\n' + snippet, re.I)
        if m:
            candidate = m.group(1).strip(' -|')
            if candidate and len(candidate) < 75:
                return candidate
    # Job-board-specific labelled organization line, not generic text.
    m = re.search(r'(?m)^\s*(UHN Foundation|Alignerr(?: Corp\.)?|Rupertsland University)\s*(?:\u2022|\|)', snippet)
    return m.group(1) if m else None

def classify(data):
    groups = defaultdict(list)
    tasks = data.get('tasks', [])
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for raw in task.get('search_results', []):
            url = normalize_url(raw.get('url'))
            if not url:
                continue
            title = str(raw.get('title') or '')
            snippet = str(raw.get('snippet') or '')
            p = urlparse(url)
            if GENERIC.search(p.path) or not INDIVIDUAL.search(url):
                kind = 'GENERAL_OR_UNCERTAIN_SOURCE'
            else:
                kind = 'INDIVIDUAL_CANDIDATE'
            explicit_closed = bool(EXPLICIT_CLOSED.search(snippet))
            deadline_mentioned = bool(CLOSED.search(snippet)) and not explicit_closed
            groups[url].append({'task_id': task.get('task_id'), 'searched_title': task.get('title'),
                'result_title': title, 'snippet': snippet, 'page_type': kind,
                'employer_candidate': employer_candidate(title, snippet),
                'explicit_closure_notice': explicit_closed,
                'deadline_mentioned_requires_date_check': deadline_mentioned})
    results = []
    for url, matches in groups.items():
        is_closed = any(x['explicit_closure_notice'] for x in matches)
        page_type = 'INDIVIDUAL_CANDIDATE' if any(x['page_type'] == 'INDIVIDUAL_CANDIDATE' for x in matches) else 'GENERAL_OR_UNCERTAIN_SOURCE'
        candidates = sorted({x['employer_candidate'] for x in matches if x['employer_candidate']})
        results.append({'url': url, 'page_type': page_type, 'employer_candidates_unconfirmed': candidates,
                        'explicit_closure_notice': is_closed,
                        'review_status': 'CLOSURE_NOTICE_REVIEW' if is_closed else 'AWAITING_OFFICIAL_VERIFICATION',
                        'verified_open': False, 'official_posting_url': None,
                        'task_ids': sorted({str(x['task_id']) for x in matches}),
                        'evidence': matches})
    results.sort(key=lambda x: (not x['explicit_closure_notice'], x['page_type'] != 'INDIVIDUAL_CANDIDATE', x['url']))
    return {'source_mode': data.get('mode'), 'total_unique_urls': len(results),
            'individual_candidates': sum(x['page_type'] == 'INDIVIDUAL_CANDIDATE' for x in results),
            'warning': 'Employer candidates, posting types, and closure notices require review; no vacancy verified open.',
            'results': results}

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', default='data/live_matching_candidates.json')
    p.add_argument('--output', default='data/stage30c_classified.json')
    a = p.parse_args()
    source = json.loads(Path(a.input).read_text(encoding='utf-8'))
    if not isinstance(source, dict) or not isinstance(source.get('tasks'), list):
        p.error('Expected Stage 30B object with tasks array')
    output = Path(a.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    result = classify(source)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Unique URLs:', result['total_unique_urls'], '| individual candidates:', result['individual_candidates'], '| Tavily credits: 0')

if __name__ == '__main__':
    main()
