
"""Transfer-item bank: 'which single change breaks requirement r?' items with verifier-checked keys.
Far items pass a counterfactual screen requiring held-out structures to alter the answer pattern relative to
training counterparts, distractors balance edit/deletion operations within target layers, and items carry a family signature."""
import random
from .model import Index
from .reqs import REQS, mutations, LAYER, REQ_MODEL
from . import build as B, metrics as M
from .pools import TRAIN_FIXED, abstract_fact

HELDOUT_OPTIONS = dict(nat="inst", s3_path="endpoint", read_path="oac", put_auth="bucket", nat_per_az=True)

def apply(base, e, m):
    f = base - {e}
    return f if m is None else (f | {m})

def op_type(m):
    return "delete" if m is None else "edit"

def heldout_params(rng, F):
    """Draw a non-empty subset of the held-out structures applicable to feature set F."""
    cand = []
    if "private" in F: cand += ["nat", "nat_per_az"]
    if "private" in F and "objid" in F: cand += ["s3_path"]
    if {"objread", "cdn"} <= set(F): cand += ["read_path"]
    if "objid" in F: cand += ["put_auth"]
    if not cand: return None
    pick = [c for c in cand if rng.random() < 0.6] or [rng.choice(cand)]
    return {k: HELDOUT_OPTIONS[k] for k in pick}

def _effects(t):
    base = t["given"] | frozenset(t["learner"]); sp = t["spec"]
    eff = {}
    for e in t["learner"]:
        for m in mutations(e, base):
            ix = Index(apply(base, e, m))
            eff[(e, m)] = frozenset(r for r in t["reqs"] if REQS[r](ix, sp) is False)
    return base, eff

def counterfactual_retains(t_far, twin, req, key, distractors):
    """True if the answer pattern survives replacing held-out structures by training counterparts."""
    if req not in twin["reqs"]:
        return False
    tb = twin["given"] | frozenset(twin["learner"]); sp = twin["spec"]
    def breaks(opt):
        e, m = opt
        if e not in tb: return None              # option refers to a held-out element
        if m is not None and m in tb: return None
        return REQS[req](Index(apply(tb, e, m)), sp) is False
    kb = breaks(key)
    if kb is not True: return False
    for d in distractors:
        db = breaks(d)
        if db is None or db is True: return False
    return True

def far_category(twin, req, key):
    """Why the keyed inference depends on a held-out structure (None if it does not)."""
    tb = twin["given"] | frozenset(twin["learner"])
    if req not in twin["reqs"]:
        return "heldout_requirement"
    e, m = key
    if e not in tb:
        return "heldout_key_element"
    if REQS[req](Index(apply(tb, e, m)), twin["spec"]) is not False:
        return "key_effect_changes"
    return None

def make_items(F, rng, far=False, n_per_task=3, min_ei=3):
    p = B.sample_params(rng, F)
    ho = heldout_params(rng, F) if far else None
    if far and ho is None: return []
    p.update(TRAIN_FIXED)
    if far: p.update(ho)
    t = B.build(F, p)
    base, effects = _effects(t)
    S, flips, _ = M.support_sets(t)
    twin = B.build(F, dict(p, **TRAIN_FIXED)) if far else None
    items = []
    reqs = [r for r in t["reqs"] if len(S[r]) >= (2 if r in ("storage_endpoint", "edge_only_reads", "egress_ha") else min_ei)]
    rng.shuffle(reqs)
    for r in reqs:
        if len(items) >= n_per_task: break
        keys = [(e, m) for (e, m), ef in effects.items() if r in ef]
        if not keys: continue
        rng.shuffle(keys)
        accepted = None
        for key in keys[:12]:
            lay_r = {LAYER[x[0]] for x in S[r]}
            pool = [(e, m) for (e, m), ef in effects.items() if ef and r not in ef and e != key[0]]
            if len(pool) < 3: continue
            rng.shuffle(pool)
            pool.sort(key=lambda o: (LAYER[o[0][0]] not in lay_r, ))      # same-layer distractors first
            chosen, used = [], {key[0]}
            # at least one distractor with the key's operation type, at least one with the other type if available
            for want in (op_type(key[1]), "delete" if op_type(key[1]) == "edit" else "edit"):
                for o in pool:
                    if o[0] in used or op_type(o[1]) != want: continue
                    chosen.append(o); used.add(o[0]); break
            for o in pool:
                if len(chosen) == 3: break
                if o[0] in used: continue
                chosen.append(o); used.add(o[0])
            if len(chosen) < 3: continue
            if not any(op_type(o[1]) == op_type(key[1]) for o in chosen): continue
            opts = [key] + chosen
            assert [r in effects[o] for o in opts] == [True, False, False, False]
            retains = counterfactual_retains(t, twin, r, key, chosen) if far else None
            if far:
                if retains or r == "cost": continue
                cat = far_category(twin, r, key)
                if cat is None: continue          # strict rule: the keyed reasoning itself must depend on a held-out structure
            accepted = (key, chosen, retains); break
        if accepted is None: continue
        key, chosen, retains = accepted
        sr = S[r]
        items.append(dict(features=sorted(F), req=r, model=REQ_MODEL[r], ei=len(sr), layers=len({LAYER[e[0]] for e in sr}),
                          far=far, heldout=sorted(ho) if ho else [], key=key, distractors=chosen,
                          key_op=op_type(key[1]), key_kind=key[0][0], key_layer=LAYER[key[0][0]],
                          key_heldout=bool(far and key[0] not in (twin["given"] | frozenset(twin["learner"]))),
                          far_category=far_category(twin, r, key) if far else None,
                          req_heldout=bool(far and r not in twin["reqs"]),
                          distractor_same_layer=sum(1 for d in chosen if LAYER[d[0][0]] in {LAYER[x[0]] for x in sr}),
                          distractor_ops="".join(op_type(d[1])[0] for d in chosen), domain=p["domain"],
                          family=f"{r}|{abstract_fact(key[0])[0]}|{op_type(key[1])}|{'+'.join(sorted(F))}"))
    return items

def screen_rate(F, rng, n_tasks=40):
    """Diagnostic: share of baseline far candidates (held-out element anywhere in S(r)) whose answer pattern survives the swap."""
    tot = keep = 0
    for _ in range(n_tasks):
        p = B.sample_params(rng, F); ho = heldout_params(rng, F)
        if ho is None: continue
        p.update(TRAIN_FIXED); p.update(ho)
        t = B.build(F, p); base, effects = _effects(t); S, _, _ = M.support_sets(t)
        twin = B.build(F, dict(p, **TRAIN_FIXED)); tb = twin["given"] | frozenset(twin["learner"])
        for r in t["reqs"]:
            if not any(e not in tb for e in S[r]): continue
            keys = [(e, m) for (e, m), ef in effects.items() if r in ef]
            pool = [(e, m) for (e, m), ef in effects.items() if ef and r not in ef]
            if not keys or len(pool) < 3: continue
            key = rng.choice(keys); ds = [o for o in pool if o[0] != key[0]]
            rng.shuffle(ds); ds2 = []; used = {key[0]}
            for o in ds:
                if o[0] in used: continue
                ds2.append(o); used.add(o[0])
                if len(ds2) == 3: break
            if len(ds2) < 3: continue
            tot += 1; keep += counterfactual_retains(t, twin, r, key, ds2)
    return keep, tot
