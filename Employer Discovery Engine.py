"""Employer discovery intake, independent of any search API.
Accepts JSON search results from a future licensed/approved search connector.
Never marks a discovered organization or URL as verified.
Usage: python employer_discovery.py --input discoveries.json --registry config/employers.json --output data/employer_candidates.json
Input: [{"name":"Organization", "jurisdiction":"AB", "municipality":"Edmonton", "website":"https://example.org", "source_url":"https://example.org/about", "category":"D"}]
"""
import argparse, json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

JURISDICTIONS={'AB','BC','MB','NB','NL','NS','NT','NU','ON','PE','QC','SK','YT'}

def normalize_name(value):
    return ' '.join(value.casefold().split())

def safe_url(value):
    if not value: return None
    p=urlsplit(value.strip())
    if p.scheme!='https' or not p.hostname or p.username or p.password:
        raise ValueError('Only public HTTPS URLs without credentials are accepted')
    return urlunsplit(('https',p.netloc.lower(),p.path.rstrip('/'),'',''))

def discover(rows, registry, previous):
    known={(normalize_name(x['name']),x['jurisdiction']) for x in registry.get('employers',[])}
    candidates={(normalize_name(x['name']),x['jurisdiction']):x for x in previous}
    stamp=datetime.now(timezone.utc).isoformat()
    stats={'input':len(rows),'added':0,'already_known':0,'invalid':0,'existing_candidates':0}
    for row in rows:
        try:
            name=row['name'].strip(); jurisdiction=row['jurisdiction'].upper().strip()
            if not name or jurisdiction not in JURISDICTIONS: raise ValueError('Invalid name or jurisdiction')
            website=safe_url(row.get('website')); source=safe_url(row.get('source_url'))
            if not source: raise ValueError('Evidence source URL required')
            key=(normalize_name(name),jurisdiction)
            if key in known: stats['already_known']+=1;continue
            if key in candidates: stats['existing_candidates']+=1;continue
            candidates[key]={'name':name,'jurisdiction':jurisdiction,'municipality':row.get('municipality'),
                'category':row.get('category'),'website_candidate':website,'evidence_url':source,
                'status':'NEEDS_EMPLOYER_IDENTITY_AND_CAREERS_VERIFICATION','discovered_at':stamp,
                'official_careers_url':None,'monitoring_enabled':False}
            stats['added']+=1
        except (KeyError,ValueError,AttributeError,TypeError): stats['invalid']+=1
    return sorted(candidates.values(),key=lambda x:(x['jurisdiction'],x['name'].casefold())),stats

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--input',required=True);ap.add_argument('--registry',default='config/employers.json');ap.add_argument('--output',default='data/employer_candidates.json');args=ap.parse_args()
    rows=json.loads(Path(args.input).read_text());registry=json.loads(Path(args.registry).read_text())
    if not isinstance(rows,list): raise SystemExit('Input must be a JSON array')
    out=Path(args.output);previous=json.loads(out.read_text()) if out.exists() else []
    candidates,stats=discover(rows,registry,previous)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(candidates,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'status':'DISCOVERY_INTAKE_ONLY_NOT_VERIFIED','statistics':stats,'total_candidates':len(candidates)},indent=2))
if __name__=='__main__':main()
