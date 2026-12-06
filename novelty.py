# 선행기술 검사 — 논문(OpenAlex)과 특허(Google Patents)를 찾아 이미 공개된 조합인지 판정
import json, re, urllib.request, urllib.parse, time
def _get(url, hdr=None):
    r = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 co2team', **(hdr or {})})
    return urllib.request.urlopen(r, timeout=60).read().decode('utf-8', 'ignore')
def papers(q, n=8):
    try:
        u = 'https://api.openalex.org/works?' + urllib.parse.urlencode({'search': q, 'per-page': n, 'select': 'doi,title,publication_year,abstract_inverted_index'})
        out = []
        for w in json.loads(_get(u))['results']:
            inv = w.get('abstract_inverted_index') or {}
            ab = ' '.join(x for _, x in sorted((p, k) for k, ps in inv.items() for p in ps))
            out.append({'kind': '논문', 'id': w.get('doi'), 'title': w.get('title'), 'year': w.get('publication_year'), 'text': ab[:700]})
        return out
    except Exception as e: return [{'kind': '논문', 'error': repr(e)[:100]}]
def patents(q, n=8):
    try:
        u = 'https://patents.google.com/xhr/query?' + urllib.parse.urlencode({'url': 'q=' + q + '&num=%d' % n, 'exp': ''})
        d = json.loads(_get(u))
        out = []
        for c in (d.get('results') or {}).get('cluster', []):
            for r in c.get('result', []):
                p = r.get('patent', {})
                out.append({'kind': '특허', 'id': p.get('publication_number'), 'title': re.sub('<[^>]+>', '', p.get('title') or ''),
                            'year': (p.get('priority_date') or '')[:4], 'text': re.sub('<[^>]+>', '', p.get('snippet') or '')[:700]})
        return out
    except Exception as e: return [{'kind': '특허', 'error': repr(e)[:100]}]
def search(c):
    comp = str(c.get('name') or '')
    words = re.findall(r'H?ZSM-\d+|SAPO-\d+|MCM-\d+|zeolite|carbide|spinel|perovskite|(?:[A-Z][a-z]?\d*)+(?:O[xX\d]*)?', comp)
    words = [w for w in dict.fromkeys(words) if len(w) > 1][:5]
    for k in (len(words), 3, 2):
        q = ' '.join(words[:k]) + ' CO2 hydrogenation'
        p = [h for h in papers(q) if 'error' not in h]
        if p: break
    return p + patents(q), q
