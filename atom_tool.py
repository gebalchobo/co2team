# 원자 단위 시뮬레이션 도구 — In2O3(111) 표면에 도핑 원소를 넣고 CHGNet으로 계산
# 지표: dE_Ov(산소 빈자리 생성에너지, 순수 In2O3 대비 eV), CO2_ads(빈자리 CO2 흡착에너지 eV)
import json, os, warnings; warnings.filterwarnings('ignore')
D = os.environ.get('TEAM_DIR', './data/')
CACHE = D + 'atom_cache.json'
def _cache():
    try: return json.load(open(CACHE))
    except Exception: return {}
def screen(M):
    c = _cache()
    if M not in c:
        from ase.spacegroup import crystal
        from ase.build import surface, molecule
        from ase.constraints import FixAtoms
        from ase.optimize import FIRE
        from chgnet.model import CHGNet, CHGNetCalculator
        calc = CHGNetCalculator(model=CHGNet.load(verbose=False), use_device='cpu')
        def E(a, steps=300):
            a.calc = calc; FIRE(a, logfile=None).run(fmax=0.05, steps=steps); return float(a.get_potential_energy())
        bulk = crystal(['In','In','O'], basis=[(0.25,0.25,0.25),(-0.0335,0,0.25),(0.3905,0.1529,0.3817)], spacegroup=206, cellpar=[10.117]*3+[90]*3)
        slab = surface(bulk, (1,1,1), 1, vacuum=8.0); slab.center(axis=2, vacuum=8.0)
        z = slab.positions[:,2]; slab.set_constraint(FixAtoms(mask=z < (z.min()+z.max())/2)); top = z.max()
        inS = [i for i,a in enumerate(slab) if a.symbol=='In' and z[i] > top-2.5]
        oS = [i for i,a in enumerate(slab) if a.symbol=='O' and z[i] > top-1.5]
        site = max(inS, key=lambda i: z[i])
        co2 = molecule('CO2'); co2.center(vacuum=8); co2.pbc = True; Eco2 = E(co2)
        s = slab.copy(); s[site].symbol = M; Es = E(s)
        best = None
        for j in sorted(oS, key=lambda j: s.get_distance(site, j, mic=True))[:3]:
            v = s.copy(); del v[j]; ev = E(v)
            if best is None or ev < best[0]: best = (ev, j, v)
        Ev, j, v = best
        m = co2.copy(); m.positions += s[j].position - m.get_center_of_mass() + [0,0,1.2]
        c[M] = dict(Ov_raw=round(Ev-Es,3), CO2_ads=round(E(v+m, 400)-Ev-Eco2,3))
        c = {**_cache(), M: c[M]}; json.dump(c, open(CACHE,'w'), ensure_ascii=False)
    ref = c.get('In', {}).get('Ov_raw')
    r = dict(c[M]); r['dE_Ov_vs_In2O3'] = round(r['Ov_raw'] - ref, 3) if ref else None
    return r
def table():
    c = _cache(); ref = c.get('In', {}).get('Ov_raw', 0)
    return {k: dict(dE_Ov=round(v['Ov_raw']-ref,3), CO2_ads=v['CO2_ads']) for k, v in sorted(c.items(), key=lambda x: x[1]['Ov_raw'])}
