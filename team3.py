# CO2 → 휘발유 촉매 탐색 v3 — 엔비디아 없이 돌아가는 '격자 전수 계산' 모드
# 모체 21종 × 도핑 원소를 체계적으로 하나씩 원자 계산(CHGNet 빈자리 + UMA 흡착)으로 채점만 함.
# 언어모델(제안·레드팀·선행기술)은 쓰지 않음 — 상위 후보만 클로드가 따로 검토.
import os, json, time, glob
import atom2
D = os.environ.get('TEAM_DIR', './data/'); LANE = os.environ.get('LANE', 'A'); SFX = '_' + LANE
def log(*a): open(D + 'team' + SFX + '.log', 'a').write(time.strftime('%m-%d %H:%M:%S ') + ' '.join(map(str, a))[:400] + '\n')
ORDER = ['In2O3', 'ZnO', 'ZrO2', 'CeO2', 'HfO2', 'MgO', 'NiO', 'CoO', 'GaN', 'TiN', 'ZrN', 'VN', 'AlN', 'InN', 'TiC', 'ZrC', 'VC', 'NbC', 'MoC', 'GaP', 'InP']
DOP = [None, 'Zn', 'Ga', 'Cu', 'Pd', 'Pt', 'Ni', 'Co', 'Fe', 'Mn', 'Cr', 'Zr', 'Ce', 'La', 'Y', 'Mg', 'Al', 'Sn', 'In', 'Ti', 'Hf', 'Nb', 'Mo', 'Re', 'Ru', 'Rh', 'Ir', 'Ag', 'Au', 'K', 'Na', 'Ca', 'Sr', 'Bi', 'Sb', 'Ge']
LANES = {'A': ORDER[0:3], 'B': ORDER[3:8], 'C': ORDER[8:14], 'D': ORDER[14:]}
if __name__ == '__main__':
    ref = atom2.screen('In2O3'); log('v3 격자 계산 시작, 기준', ref)
    done = set()
    for f in glob.glob(D + 'log3_*.jsonl'):
        done |= {(json.loads(l)['host'], json.loads(l)['dopant']) for l in open(f)}
    for d in DOP:                                   # 도핑 원소 순서로 돌며 갈래의 모체를 번갈아 계산(골고루 퍼지게)
        for h in LANES.get(LANE, ORDER):
            if (h, d) in done or d == atom2.cation(h): continue
            t0 = time.time()
            try: r = atom2.screen(h, d)
            except Exception as e: log('계산 오류', h, d, repr(e)[:150]); continue
            sc, notes = atom2.score(r, ref)
            rec = dict(host=h, dopant=d, calc=r, calc_score=sc, notes=notes, t=time.strftime('%F %T'), sec=round(time.time() - t0))
            open(D + 'log3' + SFX + '.jsonl', 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
            log('v3', h, d, '점수', sc, ' / '.join(notes)[:150])
    log('v3 이 갈래 격자 완료')
    time.sleep(3600)
