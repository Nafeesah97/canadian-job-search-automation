"""Stage 30A: offline official-employer matching SEARCH PLAN, not verification.
No API requests or Tavily credits. Does not assert employer identity/open status.
"""
import argparse
import html
import json
import re
from pathlib import Path
from urllib.parse import urlparse

DIRECT = re.compile(r'/jobs/view/|/jobs/[^/]+-\d+/?$|/job/[^/]+', re.I)

def clean_url(value):
    if not isinstance(value, str):
        return None
    value = html.unescape(value)
    match = re.search(r'href=["\']([^"\']+)', value)
    if match:
        value = match.group(1)
    value = value.strip()
    parsed = urlparse(value)
    return value if parsed.scheme in ('http', 'https') and parsed.netloc else None

def build(tasks):
    result = []
    for index, task in enumerate(tasks, 1):
        if not isinstance(task, dict) or task.get('status') != 'AWAITING_OFFICIAL_VERIFICATION':
            continue
        title = str(task.get('title') or '').strip()
        if not title:
            continue
        sources = list(dict.fromkeys(filter(None, (clean_url(u) for u in task.get('source_urls', [])))))
        employer = task.get('employer') or None
        # A search query is a hypothesis, never evidence of employer identity.
        queries = [f'"{title}" Canada official careers job application']
        if employer:
            queries.insert(0, f'"{title}" "{employer}" careers apply')
        result.append({
            'task_id': f'VER-{index:04d}', 'title': title,
            'employer': employer, 'status': 'AWAITING_OFFICIAL_VERIFICATION',
            'discovery_urls': sources,
            'individual_discovery_urls': [u for u in sources if DIRECT.search(urlparse(u).path)],
            'search_queries': queries,
            'candidate_official_urls': [], 'official_posting_url': None,
            'verified_open': False, 'requirements_checked': False,
            'eligibility_checked': False,
            'review_required': ['confirm employer from official source',
                                'confirm individual official job URL',
                                'confirm accepting applications and closing date',
                                'review essential requirements and location'],
        })
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default='data/verification_queue.json')
    parser.add_argument('--output', default='data/official_matching_tasks.json')
    args = parser.parse_args()
    tasks = json.loads(Path(args.input).read_text(encoding='utf-8'))
    if not isinstance(tasks, list):
        raise ValueError('Expected JSON array of verification tasks')
    result = build(tasks)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Official matching tasks: {len(result)} | verified open: 0 | Tavily credits: 0')

if __name__ == '__main__':
    main()
