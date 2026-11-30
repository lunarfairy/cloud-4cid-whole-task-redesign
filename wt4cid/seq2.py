
"""Sequencing engine: exhaustive depth-first enumeration of nested feature chains with shared prefix history.
Scores every chain under A1 (atomistic skill schemas) and A2 (integrated schemas) and under acquisition variants:
  full    - a skill/interaction is acquired after one earlier stage (manuscript definition)
  del     - delayed: acquisition requires two earlier stages
  p50     - partial: an acquired group of k elements counts 1 + 0.5 (k - 1) chunks instead of 1
  cov     - (A2 only) non-transitive: familiar elements are chunked by a greedy cover with earlier co-processed sets
Element identity across stages is exact fact identity (same parameter draw); at 'resource' grain, facts are first
mapped to the resource they configure."""
import itertools
from . import build as B, metrics as M
from .reqs import SKILL, mutations

RESOURCE_OWNER_POS = {  # fact kind -> index of the field naming the configured resource (resource grain)
    "vpc": 1, "subnet": 1, "igw": 1, "rt": 1, "rt_main": 2, "route": 1, "assoc": 1, "nat_gw": 1, "nat_inst": 1, "s3_endpoint": 1,
    "sg": 1, "ingress": 1, "instance": 1, "inst_sg": 1, "itype": 1, "serves": 1, "health": 1, "app_db": 1, "app_put": 1,
    "app_presign": 1, "role": 1, "allow": 1, "profile": 1, "lt_profile": 1, "bucket": 1, "bucket_allow_cf": 1, "bucket_allow_role": 1,
    "rds": 1, "db_subnet": 1, "rds_sg": 1, "alb": 1, "alb_subnet": 1, "alb_sg": 1, "listener": 1, "tg": 1, "tg_target": 1,
    "lt": 1, "lt_sg": 1, "lt_public": 1, "ami": 1, "asg": 1, "asg_subnet": 1, "asg_tg": 1, "scale_policy": 1, "cf": 1, "cf_oac": 1}
RESOURCE_FAMILY = {"rt": "rt", "route": "rt", "rt_main": "rt", "sg": "sg", "ingress": "sg", "itype": "instance", "inst_sg": "instance",
    "profile": "instance", "allow": "role", "bucket_allow_cf": "bucket", "bucket_allow_role": "bucket", "db_subnet": "rds", "rds_sg": "rds",
    "alb_subnet": "alb", "alb_sg": "alb", "listener": "alb", "tg_target": "tg", "lt_sg": "lt", "lt_public": "lt", "lt_profile": "lt",
    "asg_subnet": "asg", "asg_tg": "asg", "scale_policy": "asg", "cf_oac": "cf", "serves": "app", "health": "app", "app_db": "app",
    "app_put": "app", "app_presign": "app", "assoc": "subnet"}

def unit_of(f, grain):
    if grain == "fact":
        return f
    fam = RESOURCE_FAMILY.get(f[0], f[0])
    return (fam, f[RESOURCE_OWNER_POS[f[0]]])

def closed_sets(universe):
    U = sorted(universe)
    return [frozenset(c) for n in range(len(U) + 1) for c in itertools.combinations(U, n) if B.closed(c)]

class Prep:
    """Per-feature-set precomputation for one condition."""
    def __init__(self, params=None, support="single", grain="fact", extra_sets=()):
        self.params, self.support, self.grain = params, support, grain
        U = frozenset(B.FEATURES)
        self.sets = [c for c in closed_sets(U)] + [frozenset(x) for x in extra_sets]
        self.U = U
        self.ids = {}; self.info = {}
        for F in self.sets:
            self._prep(F)
    def _id(self, u):
        if u not in self.ids: self.ids[u] = len(self.ids)
        return self.ids[u]
    def _prep(self, F):
        t = B.build(F, self.params)
        S, flips, _ = (M.support_sets(t) if self.support == "single" else M.support_sets_pairs(t))
        g = self.grain
        unit_skill = {}
        for f in t["learner"]:
            unit_skill.setdefault(unit_of(f, g), SKILL[f[0]])
        Sr = {}
        for r, s in S.items():
            Sr[r] = frozenset(self._id(unit_of(e, g)) for e in s)
        skl = {}
        for f in t["learner"]:
            skl[self._id(unit_of(f, g))] = SKILL[f[0]]
        pairs = set()
        for s in Sr.values():
            l = sorted(s)
            for i in range(len(l)):
                for j in range(i + 1, len(l)):
                    pairs.add((l[i], l[j]))
        learner = frozenset(t["learner"])
        self.info[F] = dict(S=Sr, skill=skl, pairs=frozenset(pairs), union=frozenset().union(*Sr.values()) if Sr else frozenset(),
                            learner=learner, skills=frozenset(SKILL[f[0]] for f in learner),
                            inert=sum(1 for f in t["learner"] if f not in flips), raw=max((len(s) for s in Sr.values()), default=0),
                            sets=[s for s in Sr.values() if s])

def _uf_components(fam, seen_pairs):
    parent = {e: e for e in fam}
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    l = sorted(fam)
    for i in range(len(l)):
        for j in range(i + 1, len(l)):
            if (l[i], l[j]) in seen_pairs:
                ra, rb = find(l[i]), find(l[j])
                if ra != rb: parent[ra] = rb
    comp = {}
    for e in fam:
        comp.setdefault(find(e), 0); comp[find(e)] += 1
    return list(comp.values())

def _greedy_cover(fam, earlier_sets):
    rem = set(fam); n = 0; sizes = []
    cands = [s & fam for s in earlier_sets]
    cands = [c for c in cands if c]
    while rem:
        best = max(cands, key=lambda c: len(c & rem))
        k = len(best & rem)
        if k == 0: break
        rem -= best; n += 1; sizes.append(k)
    return sizes

def stage_scores(info, hist, variants):
    """hist: dict with sk1, sk2 (skills seen >=1, >=2 stages), el1, el2, pr1, pr2, esets (earlier support sets)."""
    out = {v: 0.0 for v in variants}
    for r, s in info["S"].items():
        if not s: continue
        sk = info["skill"]
        res = {}
        if "A1_full" in variants or "A1_p50" in variants:
            m_groups = {}
            for e in s:
                k = sk.get(e)
                if k in hist["sk1"]: m_groups[k] = m_groups.get(k, 0) + 1
            nm = len(s) - sum(m_groups.values())
            res["A1_full"] = nm + len(m_groups)
            res["A1_p50"] = nm + sum(1 + 0.5 * (k - 1) for k in m_groups.values())
        if "A1_del" in variants:
            m2 = {}
            for e in s:
                k = sk.get(e)
                if k in hist["sk2"]: m2[k] = m2.get(k, 0) + 1
            res["A1_del"] = len(s) - sum(m2.values()) + len(m2)
        if "A2_full" in variants or "A2_p50" in variants:
            fam = s & hist["el1"]
            comps = _uf_components(fam, hist["pr1"]) if fam else []
            res["A2_full"] = len(s) - len(fam) + len(comps)
            res["A2_p50"] = len(s) - len(fam) + sum(1 + 0.5 * (k - 1) for k in comps)
        if "A2_del" in variants:
            fam2 = s & hist["el2"]
            comps2 = _uf_components(fam2, hist["pr2"]) if fam2 else []
            res["A2_del"] = len(s) - len(fam2) + len(comps2)
        if "A2_cov" in variants:
            fam = s & hist["el1"]
            cov = _greedy_cover(fam, hist["esets"]) if fam else []
            res["A2_cov"] = len(s) - len(fam) + len(cov)
        for v in variants:
            if res[v] > out[v]: out[v] = res[v]
    return out

def push(hist, info):
    return dict(sk1=hist["sk1"] | info["skills"], sk2=hist["sk2"] | (hist["sk1"] & info["skills"]),
                el1=hist["el1"] | info["union"], el2=hist["el2"] | (hist["el1"] & info["union"]),
                pr1=hist["pr1"] | info["pairs"], pr2=hist["pr2"] | (hist["pr1"] & info["pairs"]),
                esets=hist["esets"] + info["sets"], lskills=hist["lskills"] | info["skills"])

EMPTY = dict(sk1=frozenset(), sk2=frozenset(), el1=frozenset(), el2=frozenset(), pr1=frozenset(), pr2=frozenset(), esets=[], lskills=frozenset())

def enumerate_chains(prep, Ks=(3, 4, 5, 6), variants=("A1_full", "A2_full"), first_filter=None, emit=None, premature=None):
    """Depth-first enumeration of strictly increasing chains F1 < ... < FK = U. emit(record) is called per chain.
    first_filter(i) selects which first-stage sets this process handles (sharding)."""
    U = prep.U
    cs = sorted([c for c in prep.sets if c != U and c <= U], key=lambda c: (len(c), sorted(c)))
    supers = {c: [d for d in cs if c < d] for c in cs}
    Kmax = max(Ks)
    def lab(ch):
        return "|".join(("+".join(sorted(ch[k] - (ch[k - 1] if k else frozenset()))) or "base") for k in range(len(ch)))
    def visit(chain, hist, stats):
        # finish the chain with U if its length is K-1 for some K
        L = len(chain)
        if L + 1 in Ks:
            info = prep.info[U]; prev = chain[-1]
            sc = stage_scores(info, hist, variants)
            st = stage_stats(info, prep.info[prev], hist)
            full = stats + [(sc, st, U)]
            emit(record(chain + [U], full, variants, lab))
        if L + 1 >= Kmax:
            return
        for d in supers[chain[-1]]:
            info = prep.info[d]
            sc = stage_scores(info, hist, variants)
            st = stage_stats(info, prep.info[chain[-1]], hist)
            visit(chain + [d], push(hist, info), stats + [(sc, st, d)])
    for i, c in enumerate(cs):
        if first_filter is not None and not first_filter(i, c): continue
        info = prep.info[c]
        sc = stage_scores(info, EMPTY, variants)
        st = stage_stats(info, None, EMPTY)
        visit([c], push(EMPTY, info), [(sc, st, c)])

def stage_stats(info, prev_info, hist):
    new_sk = len(info["skills"] - hist["lskills"])
    new_el = len(info["learner"] - (prev_info["learner"] if prev_info else frozenset()))
    return dict(raw=info["raw"], new_sk=new_sk, new_el=new_el, inert=info["inert"])

def record(chain, stages, variants, lab):
    rec = dict(K=len(chain), chain=lab(chain))
    raws = [st["raw"] for _, st, _ in stages]
    rec["A0_profile"] = "-".join(map(str, raws)); rec["A0_peak"] = max(raws)
    rec["A0_mono"] = all(a <= b for a, b in zip(raws, raws[1:]))
    for v in variants:
        prof = [sc[v] for sc, _, _ in stages]
        rec[v + "_peak"] = max(prof); rec[v + "_profile"] = "-".join(("%g" % x) for x in prof)
        rec[v + "_sum"] = sum(prof)
        rec[v + "_jump"] = max(prof[i] - (prof[i - 1] if i else 0) for i in range(len(prof)))
    rec["peak_new_skills"] = max(st["new_sk"] for _, st, _ in stages)
    rec["peak_new_elements"] = max(st["new_el"] for _, st, _ in stages)
    rec["inert_total"] = sum(st["inert"] for _, st, _ in stages)
    rec["premature"] = sum(1 for _, _, F in stages if "ami" in F and "elastic" not in F)
    rec["first_base"] = len(stages[0][2]) == 0
    return rec
