# 원자 단위 채점기 v2 — 여러 물질 표면에 도핑 원소를 넣고 CHGNet으로 4가지 지표를 계산
# 지표: E_vac(음이온 빈자리 생성), dG_H(수소 흡착), E_CO2(CO2 흡착), E_CO(CO 흡착) — 단위 eV
import json, os, warnings, numpy as np; warnings.filterwarnings('ignore')
D = os.environ.get('TEAM_DIR', './data/')
CACHE = D + 'atom2_cache.json'
# 쓸 수 있는 모체(host) 물질 — 결정 구조를 확실히 만들 수 있는 것만
HOSTS = {
 'In2O3': ('bixbyite', None), 'ZnO': ('wurtzite', (3.25, 5.21)), 'MgO': ('rocksalt', 4.21), 'NiO': ('rocksalt', 4.18),
 'CoO': ('rocksalt', 4.26), 'CeO2': ('fluorite', 5.41), 'ZrO2': ('fluorite', 5.07), 'HfO2': ('fluorite', 5.08),
 'TiN': ('rocksalt', 4.24), 'ZrN': ('rocksalt', 4.58), 'VN': ('rocksalt', 4.14), 'GaN': ('wurtzite', (3.19, 5.19)),
 'AlN': ('wurtzite', (3.11, 4.98)), 'InN': ('wurtzite', (3.54, 5.70)), 'TiC': ('rocksalt', 4.33), 'ZrC': ('rocksalt', 4.70),
 'VC': ('rocksalt', 4.16), 'NbC': ('rocksalt', 4.47), 'MoC': ('rocksalt', 4.27), 'GaP': ('zincblende', 5.45), 'InP': ('zincblende', 5.87)}
FAMILY = {'O': '산화물', 'N': '질화물', 'C': '탄화물', 'P': '인화물'}
_calc = None
_uma = None
REF = {'H': -3.477, 'O': -7.204, 'C': -7.282, 'N': -8.083}   # OC20 원자 기준 에너지(H2·H2O·CO 기준)
DE_WGS = -0.43                                               # CO + H2O -> CO2 + H2 반응 에너지(eV), CO2 기준 환산용
def _u():
    # 흡착 에너지용 UMA(메타, OC20 촉매 데이터로 학습). 없으면 None → CHGNet으로 대체
    global _uma
    if _uma is None:
        try:
            from fairchem.core import pretrained_mlip, FAIRChemCalculator
            p = os.environ.get('UMA_PATH')
            if not p:
                from huggingface_hub import hf_hub_download
                p = hf_hub_download('facebook/UMA', 'checkpoints/uma-s-1p1.pt', token=os.environ.get('HF_TOKEN'))
            _uma = FAIRChemCalculator(pretrained_mlip.load_predict_unit(p, device='cpu'), task_name='oc20')
        except Exception as e:
            _uma = False; print('UMA 사용 불가:', repr(e)[:120])
    return _uma or None
def Eads(slab, ads):
    # 표면은 고정, 흡착물만 움직여 UMA로 흡착 에너지 계산(OC20 기준). UMA가 없으면 None
    from ase.optimize import FIRE
    from ase.constraints import FixAtoms
    u = _u()
    if not u: return None
    s0 = slab.copy(); s0.info = {}; s0.set_constraint(FixAtoms(indices=list(range(len(s0))))); s0.calc = u
    e0 = s0.get_potential_energy()
    a = s0 + ads; a.info = {}; a.set_constraint(FixAtoms(indices=list(range(len(s0))))); a.calc = u
    FIRE(a, logfile=None).run(fmax=0.08, steps=120)
    return float(a.get_potential_energy() - e0 - sum(REF[x] for x in ads.get_chemical_symbols()))
def _c():
    global _calc
    if _calc is None:
        from chgnet.model import CHGNet, CHGNetCalculator
        _calc = CHGNetCalculator(model=CHGNet.load(verbose=False), use_device='cpu')
    return _calc
def E(a, steps=250, fmax=0.05):
    from ase.optimize import FIRE
    a.calc = _c(); FIRE(a, logfile=None).run(fmax=fmax, steps=steps); return float(a.get_potential_energy())
def anion(h): return [x for x in ('O', 'N', 'C', 'P') if h.endswith(x) or h.endswith(x + '2') or h.endswith(x + '3')][0]
def cation(h):
    import re; return re.match(r'[A-Z][a-z]?', h).group(0)
def build_bulk(h):
    from ase.build import bulk
    from ase.spacegroup import crystal
    kind, a = HOSTS[h]; M, X = cation(h), anion(h)
    if kind == 'bixbyite':
        return crystal(['In', 'In', 'O'], basis=[(.25, .25, .25), (-.0335, 0, .25), (.3905, .1529, .3817)], spacegroup=206, cellpar=[10.117] * 3 + [90] * 3)
    if kind == 'wurtzite': return bulk(M + X, 'wurtzite', a=a[0], c=a[1])
    if kind == 'fluorite': return bulk(M + X + X, 'fluorite', a=a)
    return bulk(M + X, kind, a=a, cubic=True)
_mol = {}
def mol(n):
    if n not in _mol:
        from ase.build import molecule
        m = molecule(n); m.center(vacuum=8); m.pbc = True; _mol[n] = E(m, 200)
    return _mol[n]
def mu(X):  # 음이온 화학 퍼텐셜(기체 기준)
    return {'O': mol('O2') / 2, 'N': mol('N2') / 2, 'C': mol('CH4') - 2 * mol('H2'), 'P': mol('PH3') - 1.5 * mol('H2')}[X]
def build_slab(h):
    from ase.build import surface
    from ase.constraints import FixAtoms
    from ase.filters import ExpCellFilter
    from ase.optimize import FIRE
    b = build_bulk(h); b.calc = _c(); FIRE(ExpCellFilter(b), logfile=None).run(fmax=0.03, steps=200)
    kind = HOSTS[h][0]
    miller = (1, 0, 0) if kind in ('wurtzite', 'rocksalt') else (1, 1, 1) if kind != 'zincblende' else (1, 1, 0)
    s = surface(b, miller, 1 if kind == 'bixbyite' else 4, vacuum=8.0)
    L = s.cell.lengths()
    s = s.repeat((max(1, int(np.ceil(8.0 / L[0]))), max(1, int(np.ceil(8.0 / L[1]))), 1)) if kind != 'bixbyite' else s
    s.center(axis=2, vacuum=8.0); z = s.positions[:, 2]
    s.set_constraint(FixAtoms(mask=z < (z.min() + z.max()) / 2)); return s
def _top(s, sym, n=1):
    z = s.positions[:, 2]; idx = [i for i, a in enumerate(s) if a.symbol == sym]
    return sorted(idx, key=lambda i: -z[i])[:n]
def _ads(s, species, site_idx, h=1.9):
    from ase.build import molecule
    from ase import Atoms
    m = Atoms('H') if species == 'H' else molecule(species)
    if species == 'CO2': m.rotate(90, 'y')
    m.positions -= m.positions[0] if species == 'CO' else m.get_center_of_mass()
    if species == 'CO' and m[0].symbol != 'C': m.positions *= -1
    m.positions += s[site_idx].position + [0, 0, h]
    return s + m
def screen(host, dopant=None):
    c = {}
    try: c = json.load(open(CACHE))
    except Exception: pass
    key = f'v3|{host}|{dopant or "-"}'
    if key in c: return c[key]
    if host not in HOSTS: return {'error': '모체 물질이 목록에 없음'}
    X, M = anion(host), cation(host)
    s0 = build_slab(host); s = s0.copy()
    site = _top(s, M)[0]
    if dopant and dopant != M: s[site].symbol = dopant
    Es = E(s)
    near = sorted(_top(s, X, 6), key=lambda j: s.get_distance(site, j, mic=True))[:2]
    ev = []
    for j in near:
        v = s.copy(); del v[j]; ev.append(E(v) + mu(X) - Es)
    Evac = min(ev)
    s.calc = _c(); Es_relaxed = s.copy()
    def ads_only(species, idx, hgt):
        full = _ads(Es_relaxed, species, idx, hgt); return full[len(Es_relaxed):]
    uH = Eads(Es_relaxed, ads_only('H', site, 1.7))
    if uH is not None:
        model = 'UMA(OC20)'
        eH = uH
        eCO2 = min(Eads(Es_relaxed, ads_only('CO2', i, 2.2)) for i in (site, near[0])) - DE_WGS
        eCO = Eads(Es_relaxed, ads_only('CO', site, 2.0))
    else:
        model = 'CHGNet'
        eH = E(_ads(s, 'H', site, 1.7)) - Es - mol('H2') / 2
        eCO2 = min(E(_ads(s, 'CO2', i, 2.2), 300) for i in (site, near[0])) - Es - mol('CO2')
        eCO = E(_ads(s, 'CO', site, 2.0), 300) - Es - mol('CO')
    Eox = 0.0
    if X != 'O':
        j = near[0]; o = s.copy(); o[j].symbol = 'O'; Eo = E(o)
        muX = {'N': mol('NH3') - 1.5 * mol('H2'), 'C': mol('CH4') - 2 * mol('H2'), 'P': mol('PH3') - 1.5 * mol('H2')}[X]
        Eox = Eo - Es + muX - (mol('H2O') - mol('H2'))
    r = dict(host=host, dopant=dopant, family=FAMILY[X], E_vac=round(Evac, 3), dG_H=round(eH + 0.24, 3),
             E_CO2=round(eCO2, 3), E_CO=round(eCO, 3), n_atoms=len(s), ads_model=model, E_ox=round(Eox, 3))
    try: c = json.load(open(CACHE))
    except Exception: c = {}
    c[key] = r; json.dump(c, open(CACHE, 'w'), ensure_ascii=False, indent=0); return r
def score(r, ref):
    # 설계 원칙 기반 채점(0~60). ref = 기준 촉매 In2O3(무도핑) 값. 경험적 창(window)이며 실험 성능 예측이 아님.
    if 'error' in r: return 0, ['계산 불가']
    notes, s = [], 0.0
    # (1) 수소 활성화: dG_H가 0에 가까울수록 좋음(사바티에 원리)
    s += 20 * max(0, 1 - abs(r['dG_H']) / 0.6); notes.append(f"수소흡착 {r['dG_H']:+.2f}")
    # (2) CO2 활성화: 적당히 강하게(-0.3 ~ -1.2 eV)
    e = r['E_CO2']; s += 15 if -1.2 <= e <= -0.3 else 15 * max(0, 1 - min(abs(e + 0.3), abs(e + 1.2)) / 0.6); notes.append(f"CO2흡착 {e:+.2f}")
    # (3) CO 독성 회피: CO가 너무 강하면 표면을 막음(-1.5 eV보다 약해야)
    s += 10 if r['E_CO'] > -1.5 else max(0, 10 - 10 * (-1.5 - r['E_CO'])); notes.append(f"CO흡착 {r['E_CO']:+.2f}")
    # (4) 빈자리: 기준 촉매보다 약간 쉬운 정도가 좋고, 음수(자발 분해)면 불안정
    d = r['E_vac'] - ref['E_vac']
    if r['E_vac'] < 0.3: notes.append('빈자리 자발 생성 — 구조 불안정'); s -= 10
    else: s += 15 * max(0, 1 - abs(d + 0.5) / 1.5)
    notes.append(f"빈자리 {r['E_vac']:.2f}(기준대비 {d:+.2f})")
    # (5) 산화 안정성: 참고용 표시만(표면 한 자리 계산은 덩어리 산화 경향을 잘 못 잡음 — 판단은 레드팀이 함)
    eo = r.get('E_ox', 0.0)
    if r['family'] != '산화물': notes.append(f'표면 1자리 산화 에너지 {eo:+.2f} eV(참고용 — 표면 한 자리 치환이라 실제 산화 경향을 과소평가할 수 있음)')
    return round(max(0, min(60, s)), 1), notes
