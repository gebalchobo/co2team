# CO2 -> 휘발유(C5-C11) 촉매 개발팀 v2 — 엔비디아 무료 모델 전용 (중국 모델 금지)
import os
# 흐름: 문헌 수집(OpenAlex 실논문) -> 성능 자료 추출 -> 제안 -> 근거 검증(DOI 대조)
#       -> 시뮬레이션(물질수지·ASF·문헌 성능 경계) -> 레드팀 2개 혈통 공격 -> 개정 -> 판정
#       레드팀은 매 차례 '공격 수첩'을 스스로 고쳐 쓴다.
import atom_tool, novelty
import json, time, urllib.request, urllib.error, urllib.parse, random, re, os, math
D = os.environ.get('TEAM_DIR', '/home/claude/co2team/')
K = os.environ.get('NVKEY') or open('/home/claude/.nvkey').read().strip()
U = 'https://integrate.api.nvidia.com/v1/chat/completions'
PROPOSER = ['nvidia/nemotron-3.5-super-vl-120b-a12b', 'nvidia/nemotron-3.5-super-vl-120b-a12b']
EXTRACT = 'nvidia/nemotron-3.5-lightning-30b-a3b'
RED = {'적1(네모트론)': 'nvidia/nemotron-3.5-super-vl-120b-a12b', '적2(미스트랄)': 'mistralai/mistral-large-4-1t-a52b'}
BAN = re.compile('deepseek|qwen|kimi|moonshot|glm|minimax|baichuan|internlm|doubao|ernie|hunyuan|stepfun|01-ai', re.I)
LANES = {
    'A': '금속산화물(In2O3, ZnZrOx 등) + 제올라이트 메탄올 경유 탠덤',
    'B': 'Fe계 개질 피셔-트롭시(Na/K 촉진 Fe, Fe5C2 등) + 제올라이트',
    'C': 'A·B에 없는 새 구조(계면 공학, 코어-셸, 이중 기능 등)',
    'D': '기존 CO2 수소화에서 거의 안 쓰인 새 활성 물질(전이금속 질화물·인화물·붕화물, 고엔트로피 산화물, MXene 등) + 제올라이트 — 선행기술과 겹치지 않는 것이 최우선'}
QUERIES = ['CO2 hydrogenation gasoline zeolite', 'CO2 hydrogenation C5+ hydrocarbons iron catalyst',
           'In2O3 ZSM-5 CO2 gasoline', 'CO2 to aromatics bifunctional catalyst', 'Na-Fe3O4 HZSM-5 CO2 gasoline',
           'CO2 hydrogenation liquid fuels tandem catalyst', 'ZnZrO zeolite CO2 hydrocarbons', 'Fe5C2 CO2 hydrogenation olefins',
           'CO2 Fischer-Tropsch potassium promoted iron', 'methanol to gasoline zeolite CO2 hydrogenation oxide']
LANE = os.environ.get('LANE', '')
SFX = ('_' + LANE) if LANE else ''
use = {'in': 0, 'out': 0, 'calls': 0}
try: use.update(json.load(open(D + 'usage' + SFX + '.json')))
except Exception: pass
def log(*a): open(D + 'team' + SFX + '.log', 'a').write(time.strftime('%m-%d %H:%M:%S ') + ' '.join(map(str, a))[:600] + '\n')

def call(m, msg, mx=4000, temp=0.6):
    assert not BAN.search(m)
    for i in range(3):
        try:
            b = json.dumps({'model': m, 'messages': [{'role': 'user', 'content': msg}], 'max_tokens': mx, 'temperature': temp,
                            'stream': True, 'stream_options': {'include_usage': True}}).encode()
            r = urllib.request.Request(U, b, {'Authorization': 'Bearer ' + K, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
            out, u = [], {}
            with urllib.request.urlopen(r, timeout=300) as resp:
                for line in resp:
                    line = line.decode('utf-8', 'ignore').strip()
                    if not line.startswith('data:') or line == 'data: [DONE]': continue
                    ev = json.loads(line[5:])
                    if ev.get('usage'): u = ev['usage']
                    for ch in ev.get('choices') or []:
                        t = (ch.get('delta') or {}).get('content')
                        if t: out.append(t)
            use['in'] += u.get('prompt_tokens', 0); use['out'] += u.get('completion_tokens', 0); use['calls'] += 1
            json.dump(use, open(D + 'usage' + SFX + '.json', 'w'))
            return ''.join(out)
        except urllib.error.HTTPError as e:
            log('HTTP', e.code, m)
            if e.code in (401, 403):
                open(D + 'alerts.txt', 'a').write(time.strftime('%F %T') + ' 키 만료(%d)\n' % e.code); raise SystemExit
            time.sleep(30 * (i + 1))
        except Exception as e:
            log('ERR', repr(e)[:200]); time.sleep(15)
    return ''

def js(t):
    m = re.search(r'\{.*\}', t or '', re.S)
    if not m: return None
    s = re.sub(r',\s*([}\]])', r'\1', m.group(0))
    try: return json.loads(s)
    except Exception: return None

# ---------- 1. 문헌 수집 (실제 논문만) ----------
def abstract(inv):
    if not inv: return ''
    pos = sorted((p, w) for w, ps in inv.items() for p in ps)
    return ' '.join(w for _, w in pos)

def build_corpus():
    if os.path.exists(D + 'corpus.json'): return json.load(open(D + 'corpus.json'))
    C = {}
    for q in QUERIES:
        for page in (1, 2):
            url = 'https://api.openalex.org/works?' + urllib.parse.urlencode({'search': q, 'per-page': 50, 'page': page,
                  'filter': 'has_abstract:true,publication_year:>2014', 'select': 'doi,title,publication_year,abstract_inverted_index,cited_by_count,primary_location'})
            try: res = json.load(urllib.request.urlopen(url, timeout=60))['results']
            except Exception as e: log('openalex', e); continue
            for w in res:
                if not w.get('doi'): continue
                doi = w['doi'].replace('https://doi.org/', '').lower()
                src = ((w.get('primary_location') or {}).get('source') or {}).get('display_name')
                C[doi] = {'doi': doi, 'title': w['title'], 'year': w['publication_year'], 'cites': w['cited_by_count'],
                          'journal': src, 'abs': abstract(w['abstract_inverted_index'])[:2500]}
            time.sleep(1)
    json.dump(C, open(D + 'corpus.json', 'w'), ensure_ascii=False)
    log('문헌 수집', len(C)); return C

# ---------- 2. 성능 자료 추출 (무손실 판독) ----------
def build_bench(C):
    done = set()
    if os.path.exists(D + 'bench.jsonl'):
        done = {json.loads(l)['doi'] for l in open(D + 'bench.jsonl')}
    rel = [c for c in C.values() if c['doi'] not in done and re.search(r'CO2|carbon dioxide', c['abs'], re.I)
           and re.search(r'gasoline|C5|aromatic|liquid|hydrocarbon', c['abs'], re.I)]
    rel.sort(key=lambda c: -c['cites'])
    from concurrent.futures import ThreadPoolExecutor
    def one(c):
        q = ('Copy the CO2 hydrogenation performance numbers stated in this abstract. Do not guess; use null if not stated. '
             'liquid_sel_pct = the stated selectivity to gasoline, C5+, C5-C11, liquid hydrocarbons or aromatics (whichever is stated, take the number even if written as ">85%"). '
             'JSON only: {"catalyst":str,"route":"methanol|FT|other","T_C":num,"P_MPa":num,"co2_conv_pct":num,'
             '"liquid_sel_pct":num,"sel_label":str,"sel_basis":"of hydrocarbons|of all carbon|unknown","co_sel_pct":num,"stability_h":num}\n\n'
             + c['title'] + '\n' + c['abs'])
        r = None
        for _ in range(2):
            r = js(call(EXTRACT, q, 8000, 0))
            if r: break
        r = r or {}
        r['c5_sel_pct'] = r.get('liquid_sel_pct')
        r['doi'] = c['doi']
        open(D + 'bench.jsonl', 'a').write(json.dumps(r, ensure_ascii=False) + '\n')
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, rel[:150]))

def bench():
    out = []
    for l in open(D + 'bench.jsonl'):
        r = json.loads(l)
        if isinstance(r.get('co2_conv_pct'), (int, float)) and isinstance(r.get('c5_sel_pct'), (int, float)): out.append(r)
    return out

def retrieve(C, text, n=12):
    words = set(re.findall(r'[A-Za-z][A-Za-z0-9\-]{2,}', text.lower()))
    sc = []
    for c in C.values():
        a = ((c['title'] or '') + ' ' + (c['abs'] or '')).lower()
        s = sum(1 for w in words if w in a) + math.log1p(c['cites']) * 0.3
        sc.append((s, c))
    sc.sort(key=lambda x: -x[0])
    return [c for _, c in sc[:n]]

# ---------- 3. 시뮬레이션 (계산으로 걸러내기) ----------
def asf_max_c5_11():
    best = 0
    for i in range(1, 99):
        a = i / 100
        f = sum(n * (1 - a) ** 2 * a ** (n - 1) for n in range(5, 12))
        best = max(best, f)
    return best  # ASF 분포가 허용하는 C5-C11 최대 질량분율

def simulate(c, B):
    flags, info = [], {}
    for k in list(c):
        if k.startswith('c5_11_sel') and k != 'c5_11_sel_pct': c['c5_11_sel_pct'] = c.pop(k)
    g = lambda k: c.get(k) if isinstance(c.get(k), (int, float)) else None
    X, S5, SCO = g('co2_conv_pct'), g('c5_11_sel_pct'), g('co_sel_pct')
    cond = c.get('conditions') or {}
    T = cond.get('T_C') if isinstance(cond.get('T_C'), (int, float)) else None
    P = cond.get('P_MPa') if isinstance(cond.get('P_MPa'), (int, float)) else None
    if None in (X, S5, SCO, T, P): return {'pass': False, 'flags': ['필수 수치 누락'], 'info': {}}
    # (1) 물질수지: 휘발유 수율 = 전환율 x (1-CO선택도) x 휘발유선택도
    y = X * (100 - SCO) / 100 * S5 / 100
    info['gasoline_yield_pct'] = round(y, 2)
    if not (0 < X < 100 and 0 <= SCO < 100 and 0 < S5 <= 100): flags.append('수치 범위 오류')
    # (2) ASF: 제올라이트 없는 FT 경로는 C5-C11 최대치에 묶임
    amax = asf_max_c5_11() * 100; info['ASF_max_C5_11'] = round(amax, 1)
    if c.get('route') == 'FT' and 'zeolite' not in json.dumps(c).lower() and S5 > amax:
        flags.append('ASF 한계 %.0f%% 초과' % amax)
    # (3) RWGS 평형: CO 선택도의 열역학적 하한은 없지만, 전환율이 RWGS+FT 평형 위로 갈 수는 없음 — 고온·저압 경고
    if T > 400: flags.append('400℃ 초과: 제올라이트 코킹·분해로 휘발유 선택도 유지 어려움')
    # (4) 문헌 성능 경계: 실제 논문 자료의 휘발유 수율 상위 경계를 넘으면 경고
    ys = sorted(r['co2_conv_pct'] * (100 - (r.get('co_sel_pct') or 0)) / 100 * r['c5_sel_pct'] / 100
                for r in B if r.get('co2_conv_pct', 0) < 100 and r.get('c5_sel_pct', 0) <= 100)
    if ys:
        top = ys[-1]; p90 = ys[int(len(ys) * 0.9)] if len(ys) > 5 else top
        info.update(lit_best_yield=round(top, 2), lit_p90_yield=round(p90, 2), n_lit=len(ys))
        if y > top * 1.3: flags.append('문헌 최고 수율(%.1f%%)의 1.3배 초과 — 근거 없는 도약' % top)
        info['beats_literature'] = y > top
    am = c.get('atom_model') or {}
    M = am.get('dopant') if isinstance(am, dict) else None
    if isinstance(M, str) and 1 <= len(M) <= 2 and M[0].isupper():
        try:
            info['atom'] = atom_tool.screen(M)
            d = info['atom'].get('dE_Ov_vs_In2O3')
            if d is not None and d < -1.5: flags.append('빈자리 과다(dE_Ov %.2f eV) — 과환원·금속 In 석출 위험' % d)
        except Exception as e: info['atom_error'] = repr(e)[:120]
    return {'pass': not flags, 'flags': flags, 'info': info}

# ---------- 4. 근거 검증 ----------
def verify_refs(c, allowed):
    refs = c.get('refs') or []
    dois = [re.sub(r'^https?://(dx\.)?doi\.org/', '', str(r.get('doi') if isinstance(r, dict) else r)).strip().lower() for r in refs]
    bad = [d for d in dois if d not in allowed]
    return {'n': len(dois), 'fake': bad, 'ok': len(dois) > 0 and not bad}

# ---------- 4b. 선행기술 검사 ----------
def prior_art(c):
    hits, q = novelty.search(c)
    hits = [h for h in hits if 'error' not in h]
    if not hits: return {'checked': False, 'query': q}
    t = call(RED['적2(미스트랄)'], '아래 촉매 제안이 아래 선행 논문·특허에 이미 공개되어 있는지 판정하라. 같은 원소 조합과 같은 용도(CO2→탄화수소)면 "공개됨". '
             '일부만 겹치면 "부분 겹침"과 겹치는 문헌 id. 판정은 문헌 문장 근거로만.\nJSON만: {"verdict":"공개됨|부분 겹침|새로움","same_as":[문헌 id],"difference":"제안만의 차이"}\n'
             f'[제안]\n{json.dumps({k: c.get(k) for k in ("name","composition","synthesis","novelty")}, ensure_ascii=False)}\n[선행기술]\n'
             + '\n'.join(f"({h['kind']} {h['id']}, {h['year']}) {h['title']}: {h['text']}" for h in hits), 6000, 0)
    v = js(t)
    if not v: v = js(call(PROPOSER[0], '다음을 JSON 하나로만 다시 써라: {"verdict":"공개됨|부분 겹침|새로움","same_as":[],"difference":""}\n' + (t or '')[-5000:], 3000, 0))
    v = v or {}
    v.update(checked=True, query=q, n_hits=len(hits), n_patents=sum(1 for h in hits if h['kind'] == '특허'))
    return v

# ---------- 5. 레드팀 ----------
def playbook():
    try: return open(D + 'redteam_playbook' + SFX + '.md').read()
    except FileNotFoundError:
        return '- 인용 논문의 수치와 제안 수치를 대조하라\n- 고전환율과 고선택도의 상충을 무시했는지 보라\n- 합성법이 주장한 구조를 실제로 만들 수 있는지 보라\n- 반응 중 상변화(탄화철 산화, 제올라이트 탈알루미늄)를 무시했는지 보라'

def redteam(c, evid, sim):
    from concurrent.futures import ThreadPoolExecutor
    prompt = (f'너는 레드팀이다. 아래 CO2→휘발유 촉매 제안을 무너뜨려라. 공격은 반드시 (가) 아래 실제 논문 초록의 구체 문장, '
              f'또는 (나) 시뮬레이션 결과에 근거해야 한다. 근거 없는 트집 금지. 참고: ASF 상한은 제올라이트 없는 FT 경로에만 적용되며 메탄올 경유·제올라이트 탠덤에는 적용되지 않는다. 문헌 최고 수율 51%는 방향족 생성물 기준이라 휘발유와 직접 비교할 때 주의하라.\n[공격 수첩]\n{playbook()}\n'
              f'[제안]\n{json.dumps(c, ensure_ascii=False)}\n[시뮬레이션]\n{json.dumps(sim, ensure_ascii=False)}\n[논문]\n'
              + '\n'.join(f"({e['doi']}) {e['title']}: {e['abs'][:900]}" for e in evid) +
              '\nJSON만: {"score":0-100,"fatal":[치명 결함],"major":[],"fix":[고치는 방법]}')
    def one(m):
        v = js(call(m, prompt, 8000, 0.3))
        if not v and m != PROPOSER[0]: v = js(call(PROPOSER[0], prompt, 8000, 0.3))
        return v or {'score': None, 'fatal': [], 'parse_fail': True}
    with ThreadPoolExecutor(2) as ex:
        res = dict(zip(RED, ex.map(one, RED.values())))
    return res

def update_playbook(redres):
    t = call(RED['적1(네모트론)'], '레드팀 공격 수첩을 고쳐 써라. 이번 공격에서 효과적이었던 새 공격 유형을 일반화해 추가하고, 중복은 합쳐라. '
             '20줄 이내, 각 줄은 "- "로 시작. 수첩만 출력.\n[현재 수첩]\n' + playbook() + '\n[이번 공격]\n' + json.dumps(redres, ensure_ascii=False)[:6000], 6000, 0.3)
    lines = [l for l in t.splitlines() if l.strip().startswith('- ')][:20]
    if len(lines) >= 4: open(D + 'redteam_playbook' + SFX + '.md', 'w').write('\n'.join(lines))

# ---------- 6. 제안·개정 ----------
SCHEMA = ('JSON만: {"name","route":"methanol|FT|other","composition","synthesis","conditions":{"T_C","P_MPa","H2_CO2","GHSV"},'
          '"co2_conv_pct"(숫자),"c5_11_sel_pct"(탄화수소 중 C5-C11 비율, 숫자),"co_sel_pct"(숫자),"stability_h"(숫자),"mechanism",'
          '"refs":[{"doi","근거로 쓴 문장"}],"novelty","risks","atom_model":{"host":"In2O3(111)","dopant":"원소기호 1개(In2O3 계열일 때만, 아니면 null)"}}')

def propose(C, lane, champs):
    seed = retrieve(C, LANES[lane] + ' CO2 hydrogenation gasoline C5+ zeolite iron oxide')
    allowed = {e['doi'] for e in seed}
    p = (f'너는 CO2 수소화 촉매 개발자다. 분야: {LANES[lane]}. 목표: CO2+H2 → 휘발유(C5-C11) 1단 공정에서 문헌 최고 수율을 넘는 촉매.\n'
         f'현재 챔피언: {[(x["name"], x["final"]) for x in champs]}\n'
         '[원자 계산 결과: In2O3(111) 표면 도핑별 산소 빈자리 생성에너지 변화 dE_Ov(eV, 음수=빈자리 쉬움)와 CO2 흡착 eV, CHGNet]\n' + json.dumps(atom_tool.table(), ensure_ascii=False) + '\n'
         '[선행기술 금지] In2O3/HZSM-5(Nat Chem 2017), Na-Fe3O4/HZSM-5(Nat Commun 2017, 미국특허 US10472573), In2O3-ZrO2/HZSM-5, ZnZrOx/제올라이트 탠덤은 이미 공개·특허된 조합이다. 이를 그대로 쓰지 말고, 구성 원소·구조·배열 중 적어도 하나가 공개 문헌·특허에 없는 조합을 제안하고 "novelty"에 무엇이 새로운지 구체적으로 적어라.\n'
         '아래 실제 논문만 근거로 써라. refs의 doi는 반드시 아래 목록에서만 고르고, 성능 수치는 인용 논문의 실측치에서 출발해 '
         '개선 이유를 메커니즘으로 설명하라. 목록에 없는 논문을 쓰면 즉시 탈락한다.\n'
         + '\n'.join(f"({e['doi']}, {e['year']}, {e['journal']}) {e['title']}: {e['abs'][:900]}" for e in seed) + '\n' + SCHEMA)
    return js(call(random.choice(PROPOSER), p, 16000, 0.8)), seed, allowed

def revise(c, red, sim, seed):
    p = ('레드팀 공격을 받았다. 치명 결함을 고치거나, 고칠 수 없으면 수치를 현실적으로 낮춰라. 근거 doi는 아래 목록에서만.\n'
         f'[원안]\n{json.dumps(c, ensure_ascii=False)}\n[레드팀]\n{json.dumps(red, ensure_ascii=False)}\n[시뮬레이션]\n{json.dumps(sim, ensure_ascii=False)}\n[논문]\n'
         + '\n'.join(f"({e['doi']}) {e['title']}: {e['abs'][:600]}" for e in seed) + '\n' + SCHEMA)
    return js(call(PROPOSER[0], p, 16000, 0.4))

def champs():
    import glob
    out = []
    for f in glob.glob(D + 'champions*.jsonl'):
        out += [json.loads(l) for l in open(f)]
    return sorted(out, key=lambda x: -x['final'])[:5]

# ---------- 본 순환 ----------
if __name__ == '__main__':
    C = build_corpus()
    if not os.path.exists(D + 'bench.done'):
        build_bench(C); open(D + 'bench.done', 'w').write('1')
    B = bench(); log('문헌 성능 자료', len(B))
    rnd = 0
    while True:
        rnd += 1
        for lane in ([LANE] if LANE in LANES else LANES):
            c, seed, allowed = propose(C, lane, [])
            if not c: log(lane, '제안 해석 실패'); continue
            for it in range(3):  # 개발 -> 레드팀 -> 개정, 최대 3회
                ref = verify_refs(c, allowed); sim = simulate(c, B); pa = prior_art(c)
                if pa.get('verdict') == '공개됨': sim['flags'].append('선행기술에 이미 공개됨: ' + ', '.join(map(str, pa.get('same_as') or []))[:200]); sim['pass'] = False
                red = redteam(c, seed, sim)
                sc = [v['score'] for v in red.values() if isinstance(v.get('score'), (int, float))]
                rs = min(sc) if sc else 0
                fatal = sum(len(v.get('fatal') or []) for v in red.values())
                final = rs if (ref['ok'] and sim['pass']) else min(rs, 30)
                rec = dict(c, lane=lane, round=rnd, iter=it, refcheck=ref, sim=sim, prior_art=pa, red=red, final=final, t=time.strftime('%F %T'))
                open(D + 'log' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
                log(f'R{rnd}{lane}{it}', c.get('name'), '최종', final, '레드', rs, '치명', fatal, '가짜인용', len(ref['fake']), '선행', pa.get('verdict'), '시뮬', sim['flags'])
                if final >= 60:
                    # 유망 후보: 엔비디아 쪽 추가 개정을 멈추고 비공개 금고에만 보관(약관 §2.6·§3.3 대응)
                    open(D + 'vault' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
                    log(f'R{rnd}{lane}{it}', '금고 보관(엔비디아 개정 중단)', final); break
                if ref['ok'] and sim['pass'] and fatal == 0 and rs >= 70:
                    open(D + 'champions' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n'); break
                n = revise(c, red, sim, seed)
                if not n: break
                c = n
            update_playbook(red)
