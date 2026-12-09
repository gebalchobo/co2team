# CO2 → 휘발유 촉매 탐색팀 v2 — "AI는 조합만 제안, 채점은 원자 계산"
# 흐름: 제안(원소 조합·구조, 수치 금지) → 다양성 검사 → 원자 계산 채점 → 선행기술 검사 → 레드팀(실현성) → 최종 점수
import os, json, time, random, collections, glob
import team, atom2
from team import call, js, log, prior_art, RED, PROPOSER, D, SFX, LANE
LANES2 = {
 'A': ['In2O3', 'ZnO', 'CeO2', 'ZrO2', 'HfO2', 'MgO', 'NiO', 'CoO'],
 'B': ['TiN', 'ZrN', 'VN', 'GaN', 'AlN', 'InN'],
 'C': ['TiC', 'ZrC', 'VC', 'NbC', 'MoC'],
 'D': list(atom2.HOSTS)}
DOPANTS = 'Li Na K Mg Ca Sr Ba Sc Y La Ce Ti Zr Hf V Nb Ta Cr Mo W Mn Re Fe Ru Co Rh Ir Ni Pd Pt Cu Ag Au Zn Cd Al Ga In Sn Pb Bi Sb Si Ge'.split()
def history():
    out = []
    for f in glob.glob(D + 'log2_*.jsonl'): out += [json.loads(l) for l in open(f)]
    return out
def propose(lane, hist):
    hosts = LANES2[lane]
    recent = collections.Counter(h.get('host') for h in hist[-60:])
    banned = [h for h, n in recent.items() if n > 12]                       # 쏠림 제한(최근 60건 중 20% 초과 금지)
    tried = sorted({f"{h.get('host')}+{h.get('dopant')}" for h in hist})[-150:]
    p = ('너는 CO2 수소화(→메탄올→제올라이트에서 휘발유) 촉매의 활성 금속상 설계자다. 성능 수치는 절대 쓰지 마라(계산으로 잰다).\n'
         f'모체 물질은 다음 중에서만: {hosts}. 지금 쏠림 때문에 금지된 모체: {banned}.\n'
         f'도핑 원소는 다음 중 1개 또는 없음: {DOPANTS}.\n'
         f'이미 시험한 조합(반복 금지): {tried}\n'
         '좋은 활성상은 (1) 수소를 적당한 세기로 잡고 (2) CO2를 적당히 잡아 활성화하며 (3) CO에 막히지 않고 (4) 음이온 빈자리가 In2O3보다 약간 쉽게 생기되 구조가 무너지지 않는다.\n'
         'JSON만: {"host":"모체","dopant":"원소 또는 null","zeolite":"HZSM-5|SAPO-11|SAPO-34|Beta|MOR|none","idea":"왜 이 조합인지(물리화학 원리, 3문장)","synthesis":"합성 방법 한 줄"}')
    c = js(call(random.choice(PROPOSER), p, 6000, 0.9))
    if not c or c.get('host') not in hosts or c.get('host') in banned: return None
    if c.get('dopant') in (None, 'null', '', 'None'): c['dopant'] = None
    elif c['dopant'] not in DOPANTS: return None
    return c
def redteam2(c, r, sc, notes):
    p = ('너는 레드팀이다. 아래 촉매 조합과 원자 계산 결과를 보고 실현성만 공격하라: 이 도핑이 실제로 격자에 들어가는가(이온 반경·산화수), '
         '반응 조건(250~350℃, 3~5 MPa, H2/CO2=3, 물 생성)에서 상이 유지되는가(질화물·탄화물·인화물의 물·CO2에 의한 산화 포함; E_ox는 표면 한 자리 참고값), 합성법이 그 구조를 만드는가, 계산 모델의 한계로 지표가 틀렸을 가능성. 감점은 치명 결함이 확실할 때만 크게, 불확실하면 작게.\n'
         f'[조합]{json.dumps(c, ensure_ascii=False)}\n[계산]{json.dumps(r, ensure_ascii=False)}\n[계산 점수]{sc} {notes}\n'
         'JSON만: {"penalty":0-20,"fatal":[치명 결함],"comment":"한두 문장"}')
    outs = []
    for m in RED.values():
        v = js(call(m, p, 6000, 0.2))
        if v and isinstance(v.get('penalty'), (int, float)): outs.append(v)
    if not outs: return {'penalty': 10, 'fatal': [], 'comment': '레드팀 응답 없음 — 기본 감점'}
    avg = sum(min(20, v['penalty']) for v in outs) / len(outs)        # 두 레드팀 평균(한쪽 극단값에 끌려가지 않게)
    return {'penalty': round(avg, 1), 'fatal': [f for v in outs for f in (v.get('fatal') or [])][:6], 'comment': ' / '.join(str(v.get('comment', ''))[:150] for v in outs)}
if __name__ == '__main__':
    ref = atom2.screen('In2O3'); log('v2 시작, 기준 In2O3', ref)
    while True:
        for lane in ([LANE] if LANE in LANES2 else LANES2):
            hist = history()
            c = None
            for _ in range(3):
                c = propose(lane, hist)
                if c: break
            if not c: log(lane, '제안 실패'); continue
            try: r = atom2.screen(c['host'], c['dopant'])
            except Exception as e: log(lane, '계산 오류', repr(e)[:150]); continue
            sc, notes = atom2.score(r, ref)
            pa = prior_art({'name': f"{c['dopant'] or ''}-{c['host']} {c['zeolite']}", 'composition': c['host']})
            if pa.get('verdict') not in ('새로움', '부분 겹침', '공개됨'):
                pa = prior_art({'name': f"{c['dopant'] or ''}-{c['host']} {c['zeolite']}", 'composition': c['host']})
            if pa.get('verdict') not in ('새로움', '부분 겹침', '공개됨'): pa['verdict'] = '판정 실패'
            nov = {'새로움': 30, '부분 겹침': 10}.get(pa.get('verdict'), 0)
            red = redteam2(c, r, sc, notes)
            final = round(max(0, sc + nov - red.get('penalty', 10)), 1)
            rec = dict(c, lane=lane, calc=r, calc_score=sc, notes=notes, prior_art=pa, novelty=nov, red=red, final=final, t=time.strftime('%F %T'))
            open(D + 'log2' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
            log(f'v2 {lane}', c['host'], c['dopant'], c['zeolite'], '계산', sc, '새로움', nov, '감점', red.get('penalty'), '최종', final)
            if final >= 60: open(D + 'vault' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
