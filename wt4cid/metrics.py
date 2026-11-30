
"""Element-interactivity metrics computed by single-element perturbation of a verified reference solution."""
from collections import defaultdict
from .model import Index
from .reqs import REQS, mutations, SKILL, LAYER, REQ_MODEL

def support_sets(task):
    """S(r) = learner elements e such that some plausible single error in e flips requirement r."""
    given = task["given"]; L = list(task["learner"]); base = given | frozenset(L)
    ix0 = Index(base); sp = task["spec"]
    ref = {r: REQS[r](ix0, sp) for r in task["reqs"]}
    assert all(v is True for v in ref.values()), ("reference fails", [r for r, v in ref.items() if v is not True])
    S = {r: set() for r in task["reqs"]}
    flips = defaultdict(set)  # element -> set of reqs flipped
    n_mut = 0
    for e in L:
        rest = base - {e}
        for m in mutations(e, base):
            facts = rest if m is None else (rest | {m})
            ix = Index(facts); n_mut += 1
            for r in task["reqs"]:
                if REQS[r](ix, sp) is False:          # A requirement flips only when it is violated (N/A is not a flip)
                    S[r].add(e); flips[e].add(r)
    return S, flips, n_mut

def kind(e):
    return e[0]

def effective_load(Sr, mastered, unit="skill"):
    """Chunk count for one requirement: unmastered elements count individually, each mastered skill counts once."""
    key = (lambda e: SKILL[kind(e)]) if unit == "skill" else (lambda e: LAYER[kind(e)])
    raw = [e for e in Sr if key(e) not in mastered]
    chunks = {key(e) for e in Sr if key(e) in mastered}
    return len(raw) + len(chunks)

def task_metrics(task, mastered=frozenset(), unit="skill"):
    S, flips, n_mut = support_sets(task)
    L = task["learner"]
    sizes = {r: len(s) for r, s in S.items()}
    eff = {r: effective_load(s, mastered, unit) for r, s in S.items()}
    layers = {r: len({LAYER[kind(e)] for e in s}) for r, s in S.items()}
    skills_used = sorted({SKILL[kind(e)] for e in L})
    # element interaction graph: elements interact when they co-occur in a support set
    adj = defaultdict(set)
    for s in S.values():
        s = list(s)
        for i in range(len(s)):
            for j in range(i + 1, len(s)):
                adj[s[i]].add(s[j]); adj[s[j]].add(s[i])
    seen, comp = set(), 0
    for e in L:
        if e in seen or e not in adj: continue
        stack, c = [e], 0
        while stack:
            x = stack.pop()
            if x in seen: continue
            seen.add(x); c += 1; stack.extend(adj[x] - seen)
        comp = max(comp, c)
    inert = [e for e in L if e not in flips]
    return dict(n_elements=len(L), n_reqs=len(task["reqs"]), ei_max=max(sizes.values()),
                ei_mean=sum(sizes.values()) / len(sizes), ei_by_req=sizes, eff_by_req=eff,
                eff_max=max(eff.values()), layers_by_req=layers, layers_max=max(layers.values()),
                skills=skills_used, n_skills=len(skills_used), new_skills=sorted(set(skills_used) - set(mastered)),
                largest_component=comp, n_inert=len(inert), n_mutants=n_mut, support=S)


def support_sets_pairs(task):
    """Sensitivity variant: S(r) also includes elements that flip r only jointly with one other single error."""
    S1, flips, n = support_sets(task)
    given = task["given"]; L = list(task["learner"]); base = given | frozenset(L); sp = task["spec"]
    muts = [(e, m) for e in L for m in mutations(e, base)]
    single = []
    for e, m in muts:
        f = (base - {e}) if m is None else ((base - {e}) | {m}); ix = Index(f)
        single.append({r for r in task["reqs"] if REQS[r](ix, sp) is False})
    S = {r: set(s) for r, s in S1.items()}
    for i in range(len(muts)):
        for j in range(i + 1, len(muts)):
            (e1, m1), (e2, m2) = muts[i], muts[j]
            if e1 == e2: continue
            f = base - {e1, e2}
            if m1 is not None: f = f | {m1}
            if m2 is not None: f = f | {m2}
            ix = None
            for r in task["reqs"]:
                if r in single[i] or r in single[j]: continue
                if e1 in S[r] and e2 in S[r]: continue
                if ix is None: ix = Index(f)
                if REQS[r](ix, sp) is False: S[r].update([e1, e2])
    return S, flips, n
