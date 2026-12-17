"""Safe starter engine: employer registry, vacancy intake, deduplication and audit.
No live scraping, AI assessment or email is implemented yet.
Usage: python job_research_engine.py --config config/search_profile.json --employers config/employers.json --db data/jobs.db --report reports/latest.md
Optional: --import-json path/to/discovered_vacancies.json (a list of vacancy objects).
"""
import argparse, hashlib, json, sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit, urlunsplit

SCHEMA = '''
CREATE TABLE IF NOT EXISTS employers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, jurisdiction TEXT NOT NULL, category TEXT, careers_url TEXT, last_checked TEXT, UNIQUE(name,jurisdiction));
CREATE TABLE IF NOT EXISTS vacancies (id INTEGER PRIMARY KEY, dedupe_key TEXT UNIQUE NOT NULL, employer TEXT NOT NULL, title TEXT NOT NULL, location TEXT, requisition_id TEXT, url TEXT, status TEXT NOT NULL DEFAULT 'DISCOVERED', work_arrangement TEXT, employment_type TEXT, closing_date TEXT, score INTEGER, recommendation TEXT, evidence TEXT, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, last_reported TEXT);
CREATE TABLE IF NOT EXISTS application_tracking (id INTEGER PRIMARY KEY, employer TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, reason TEXT, UNIQUE(employer,title));
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, state TEXT NOT NULL, discovery_attempted INTEGER NOT NULL DEFAULT 0, notes TEXT);
CREATE TABLE IF NOT EXISTS coverage (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, jurisdiction TEXT, category TEXT, source TEXT, outcome TEXT NOT NULL, checked_at TEXT, FOREIGN KEY(run_id) REFERENCES runs(id));
'''

def norm(s): return ' '.join((s or '').casefold().split())
def canonical_url(url):
    if not url: return ''
    parts=urlsplit(url.strip())
    if parts.scheme not in ('http','https') or not parts.netloc: raise ValueError('Expected an absolute HTTP(S) vacancy URL')
    return urlunsplit((parts.scheme.lower(),parts.netloc.lower(),parts.path.rstrip('/'),'',''))
def vacancy_key(v):
    base='|'.join([norm(v['employer']),norm(v['title']),norm(v.get('location'))])
    identity=norm(v.get('requisition_id')) or canonical_url(v.get('url'))
    return hashlib.sha256((base+'|'+identity).encode()).hexdigest()
def now(): return datetime.now(ZoneInfo('America/Edmonton')).isoformat(timespec='seconds')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--config',default='config/search_profile.json'); ap.add_argument('--employers',default='config/employers.json'); ap.add_argument('--db',default='data/jobs.db'); ap.add_argument('--report',default='reports/latest.md'); ap.add_argument('--import-json'); args=ap.parse_args()
    config=json.loads(Path(args.config).read_text(encoding='utf-8'))
    registry=json.loads(Path(args.employers).read_text(encoding='utf-8'))
    db=Path(args.db); db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db); con.executescript(SCHEMA)
    for e in registry.get('employers',[]):
        con.execute('INSERT INTO employers(name,jurisdiction,category,careers_url,last_checked) VALUES(?,?,?,?,?) ON CONFLICT(name,jurisdiction) DO UPDATE SET category=excluded.category, careers_url=COALESCE(excluded.careers_url,employers.careers_url)',(e['name'],e['jurisdiction'],e.get('category'),e.get('careers_url'),e.get('last_checked')))
    for a in config.get('tracking',{}).get('application_history',[]):
        con.execute('INSERT OR IGNORE INTO application_tracking(employer,title,status,reason) VALUES(?,?,?,?)',(a['employer'],a['title'],a['status'],a.get('note')))
    for a in config.get('tracking',{}).get('excluded_opportunities',[]):
        con.execute('INSERT OR IGNORE INTO application_tracking(employer,title,status,reason) VALUES(?,?,?,?)',(a['employer'],a['title'],'DECLINED',a.get('reason')))
    imported=0
    if args.import_json:
        items=json.loads(Path(args.import_json).read_text(encoding='utf-8'))
        if not isinstance(items,list): raise ValueError('Import must be a JSON array')
        for v in items:
            if not v.get('employer') or not v.get('title'): raise ValueError('Vacancy requires employer and title')
            key=vacancy_key(v)
            # External discoveries NEVER become verified without a separate official-source verification process.
            con.execute('''INSERT INTO vacancies(dedupe_key,employer,title,location,requisition_id,url,status,work_arrangement,employment_type,closing_date,evidence,first_seen,last_seen)
                VALUES(?,?,?,?,?,?,'DISCOVERED',?,?,?,?,?,?)
                ON CONFLICT(dedupe_key) DO UPDATE SET last_seen=excluded.last_seen''',
                (key,v['employer'],v['title'],v.get('location'),v.get('requisition_id'),v.get('url'),v.get('work_arrangement'),v.get('employment_type'),v.get('closing_date'),v.get('evidence'),now(),now()))
            imported+=1
    run_state='INTAKE_ONLY' if args.import_json else 'NOT_SEARCHED'
    con.execute('INSERT INTO runs(started_at,state,discovery_attempted,notes) VALUES(?,?,0,?)',(now(),run_state,'No live discovery or official vacancy verification was performed'))
    con.commit()
    total=con.execute('SELECT COUNT(*) FROM employers').fetchone()[0]
    pending=con.execute("SELECT COUNT(*) FROM vacancies WHERE status='DISCOVERED'").fetchone()[0]
    report=f'''# Canadian Job Search Researcher\n\n**Run:** {now()}\n\n**Status:** {run_state}. This is a setup/intake run, **not a completed job search**.\n\n- Employer seeds registered: {total}\n- Vacancy records imported in this run: {imported}\n- Discovered vacancies awaiting verification: {pending}\n- New verified open vacancies: **not assessed** (no live search or verification performed)\n\n## Coverage\nNo provinces, territories or employer portals were searched in this run.\n\n## Next implementation stages\nConnect permitted discovery sources, verify original employer postings, assess eligibility and fit, preserve state across GitHub runs, then configure email and scheduling.\n'''
    out=Path(args.report);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(report,encoding='utf-8')
    con.close(); print(report)
if __name__=='__main__': main()
