"""Budgeted read-only Tavily discovery. Uses credit_ledger.py shared reservations.
IMPORTANT: Persist ledger between runs; serialize all workflows using Tavily.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from credit_ledger import reserve

REGIONS = [
 ('Alberta','Edmonton Alberta Canada nonprofit health research employers careers'),
 ('Manitoba','Winnipeg Manitoba Canada health data research nonprofit careers'),
 ('Saskatchewan','Saskatoon Regina Saskatchewan Canada public health research careers'),
 ('Ontario','Ontario Canada community health evaluation research employers careers'),
 ('British Columbia','British Columbia Canada health analytics research nonprofit careers'),
 ('Other Canada','Atlantic Canada Quebec territories health research nonprofit careers'),
]

def read(path, default):
    p=Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default

def save(path, obj):
    p=Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    tmp.replace(p)

def api_search(key, query, depth):
    body=json.dumps({'query':query,'search_depth':depth,'max_results':10,
                     'include_answer':False,'include_raw_content':False}).encode('utf-8')
    req=Request('https://api.tavily.com/search',data=body,method='POST',headers={
        'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urlopen(req,timeout=35) as response:
        return json.load(response)

def run(config, ledger, output, key, queries, call=api_search):
    depth=config['tavily'].get('search_depth','basic')
    if depth not in ('basic','advanced'):
        raise ValueError('Unsupported search depth')
    cost=2 if depth=='advanced' else 1
    results=read(output,[])
    if not isinstance(results,list): raise ValueError('Output must be list')
    known={r.get('url') for r in results if isinstance(r,dict)}
    attempts=0
    for region, query in queries:
        # Reserve before every request. Failed or uncertain requests remain charged conservatively.
        state, approved=reserve(config,read(ledger,{}),1,cost)
        if not approved:
            print('Budget exhausted; stopping')
            break
        save(ledger,state)
        attempts+=1
        try:
            response=call(key,query,depth)
        except (HTTPError,URLError,TimeoutError,ValueError) as exc:
            print('Request failed:',region,type(exc).__name__,'reserved credit retained')
            continue
        for hit in response.get('results',[]):
            url=hit.get('url')
            if not url or url in known: continue
            known.add(url)
            results.append({'region_query':region,'title':hit.get('title',''),
                            'url':url,'snippet':hit.get('content',''),
                            'discovered_utc':dt.datetime.now(dt.timezone.utc).date().isoformat(),
                            'status':'UNVERIFIED_SEARCH_RESULT'})
        save(output,results)
    print('Requests reserved:',attempts,'| candidate source URLs:',len(results))
    return attempts

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--config',default='config/job_sources.json')
    p.add_argument('--ledger',default='data/tavily_ledger.json')
    p.add_argument('--output',default='data/employer_discovery_candidates.json')
    p.add_argument('--max-requests',type=int,default=1)
    p.add_argument('--dry-run',action='store_true')
    args=p.parse_args()
    if not 0<=args.max_requests<=30: p.error('max-requests must be 0..30')
    config=read(args.config,{})
    if args.dry_run:
        state,n=reserve(config,read(args.ledger,{}),min(args.max_requests,len(REGIONS)),
                        2 if config['tavily'].get('search_depth')=='advanced' else 1)
        print('DRY RUN; permitted requests:',n,'| simulated ledger:',state)
        return
    key=os.environ.get('TAVILY_API_KEY')
    if not key: raise SystemExit('Missing TAVILY_API_KEY')
    run(config,args.ledger,args.output,key,REGIONS[:args.max_requests])

if __name__=='__main__': main()
