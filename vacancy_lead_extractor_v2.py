"""Offline vacancy lead extraction from search results. No Tavily requests.
Recognizes individual posting URLs and cautiously parses labelled headings in snippets.
All discoveries remain UNVERIFIED except explicit closed notices on individual pages.
"""
import argparse
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

CLOSED = re.compile(r'(this position has been closed|no longer accepting applications|applications are closed)', re.I)
JOB_WORD = re.compile(r'\b(research|analyst|coordinator|epidemiolog|evaluation|biostatistic|data|policy|quality|surveillance)\b', re.I)
JOB_BOARD = ('linkedin.com','workopolis.com','ziprecruiter.com','indeed.com','jooble.org','glassdoor.ca')
BAD_TITLES = re.compile(r'^(\d+\s+(?:best|jobs)|job search|health research jobs|research associate jobs)',re.I)

def clean_url(value):
    value = html.unescape(str(value or ''))
    m = re.search(r'href=["\']([^"\']+)', value)
    return (m.group(1) if m else value).strip()

def clean_text(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', str(value or '')))).strip()

def specific_url(url):
    path = urlparse(url).path.lower()
    host = (urlparse(url).hostname or '').lower()
    if 'linkedin.com' in host:
        return '/jobs/view/' in path
    if 'indeed.com' in host:
        return '/viewjob' in path
    return bool(re.search(r'/jobs?/[^/]+(?:-\d+)?$',path)) and '/jobs/search' not in path

def record(title, employer, url, origin, status, confidence):
    return {'title':title,'employer':employer or None,'discovery_url':url,
            'origin_search_url':origin,'status':status,'confidence':confidence,
            'official_posting_url':None,'eligibility':'NOT_ASSESSED',
            'recommendation':'DO_NOT_RECOMMEND' if status=='CLOSED' else 'NOT_ASSESSED'}

def extract(records):
    leads=[]; seen=set()
    for item in records:
        if not isinstance(item,dict): continue
        url=clean_url(item.get('url'))
        if urlparse(url).scheme not in ('http','https') or not urlparse(url).hostname: continue
        title=clean_text(item.get('title'))
        snippet=str(item.get('snippet') or '')
        if specific_url(url) and JOB_WORD.search(title) and not BAD_TITLES.search(title):
            name=re.split(r'\s+(?:at|[-–—])\s+',title,maxsplit=1)[0].strip()
            status='CLOSED' if CLOSED.search(snippet) else 'UNVERIFIED'
            key=('individual',url.lower())
            if key not in seen:
                leads.append(record(name,None,url,url,status,'INDIVIDUAL_PAGE_TITLE'))
                seen.add(key)
        # Parse only explicit markdown job headings. No employer inference from adjacent snippets.
        for heading in re.findall(r'(?:^|\n)\s*#{2,4}\s+([^\n]{5,120})',snippet):
            name=clean_text(heading)
            if not JOB_WORD.search(name) or BAD_TITLES.search(name): continue
            if 'jobs in ' in name.lower() or 'jobs hiring' in name.lower(): continue
            key=('snippet',name.lower(),url.lower())
            if key in seen: continue
            seen.add(key)
            leads.append(record(name,None,url,url,'UNVERIFIED','HEADING_ONLY_EMPLOYER_UNKNOWN'))
    return leads

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',default='data/employer_discovery_candidates.json')
    p.add_argument('--output',default='data/individual_vacancy_leads.json')
    a=p.parse_args()
    items=json.loads(Path(a.input).read_text(encoding='utf-8'))
    if not isinstance(items,list): raise ValueError('Expected JSON list')
    results=extract(items)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Extracted lead candidates:',len(results),'| verified open: 0')

if __name__=='__main__': main()
