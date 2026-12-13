# 선행기술 1차 선별 — 엔비디아 무료 모델(네모트론)이 '단순 판독'만 맡음.
# 후보 조합은 네모트론에 보내지 않는다: 네모트론은 논문 초록에서 '촉매 조성·반응'만 뽑고, 후보와의 대조는 이 컴퓨터에서 코드로 한다.
import json, re, sys, time, urllib.request, urllib.parse
K = open('/home/claude/.nvkey').read().strip()
M = 'nvidia/nemotron-3.5-lightning-30b-a3b'
use = {'in': 0, 'out': 0}
def oa(q, n=12):
    u = 'https://api.openalex.org/works?' + urllib.parse.urlencode({'search': q, 'per-page': n, 'select': 'doi,title,publication_year,abstract_inverted_index'})
    out = []
    for w in json.load(urllib.request.urlopen(u, timeout=60))['results']:
        inv = w.get('abstract_inverted_index') or {}
        ab = ' '.join(x for _, x in sorted((p, k) for k, ps in inv.items() for p in ps))
        out.append(dict(doi=w.get('doi'), title=w.get('title') or '', year=w.get('publication_year'), abs=ab[:1500]))
    return out
def nv(prompt):
    b = json.dumps({'model': M, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': 6000, 'temperature': 0}).encode()
    r = urllib.request.Request('https://integrate.api.nvidia.com/v1/chat/completions', b, {'Authorization': 'Bearer ' + K, 'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(r, timeout=300)); u = d.get('usage', {})
    use['in'] += u.get('prompt_tokens', 0); use['out'] += u.get('completion_tokens', 0)
    return d['choices'][0]['message'].get('content') or ''
def extract(papers):
    # 네모트론: 초록마다 촉매 조성과 반응만 그대로 옮겨 적기(후보 정보 없음)
    txt = '\n'.join(f'[{i}] {p["title"]}. {p["abs"]}' for i, p in enumerate(papers))
    t = nv('For each numbered abstract, list every catalyst composition mentioned (chemical formulas, including dopants and supports) '
           'and whether the paper studies CO2 hydrogenation (to methanol/hydrocarbons/CO). Copy, do not guess. '
           'JSON only: {"items":[{"i":0,"compositions":["..."],"co2_hydrogenation":true}]}\n\n' + txt)
    m = re.search(r'\{.*\}', t, re.S)
    try: return json.loads(m.group(0))['items'] if m else []
    except Exception: return []
EL = re.compile(r'[A-Z][a-z]?')
def match(host, dopant, comp):
    els = set(EL.findall(comp)); hm = EL.findall(host)[0]; an = EL.findall(host)[-1]
    name = comp.lower()
    has_d = dopant is None or dopant in els or dopant.lower() in name
    return hm in els and an in els and has_d
def check(host, dopant):
    qs = [f'{dopant or ""} doped {host} CO2 hydrogenation', f'{dopant or ""} {host} catalyst CO2 methanol']
    papers = {}
    for q in qs:
        for p in oa(q): papers[p['doi'] or p['title']] = p
    papers = list(papers.values())
    hits = []
    for k in range(0, len(papers), 6):
        chunk = papers[k:k + 6]
        for it in extract(chunk):
            i = it.get('i')
            if not isinstance(i, int) or i >= len(chunk): continue
            for c in it.get('compositions') or []:
                if match(host, dopant, str(c)):
                    hits.append(dict(doi=chunk[i]['doi'], year=chunk[i]['year'], title=chunk[i]['title'][:120], comp=c, co2=it.get('co2_hydrogenation')))
    same = [h for h in hits if h['co2']]
    verdict = '겹침(같은 조성·같은 반응)' if same else ('부분 겹침(같은 조성·다른 반응)' if hits else '새로움(이번 검색 범위)')
    return dict(host=host, dopant=dopant, papers=len(papers), verdict=verdict, hits=(same or hits)[:3])
if __name__ == '__main__':
    out = [check(h, None if d == '-' else d) for h, d in (a.split('+') for a in sys.argv[1:])]
    print(json.dumps(out, ensure_ascii=False, indent=1)); print('네모트론 토큰', use)
