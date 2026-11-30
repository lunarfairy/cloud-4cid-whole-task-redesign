
"""Task-class pools: generated whole tasks with verified reference solutions, variability and fading checks."""
import random, re
from itertools import combinations
from .model import Index
from .reqs import REQS, SKILL, LAYER
from . import build as B, metrics as M

# Held-out structures reserved for far transfer: NAT instance, storage gateway endpoint, origin access control,
# resource-based bucket policy for the server role, and per-zone NAT with per-zone private route tables.
TRAIN_FIXED = dict(nat="gw", s3_path="nat", read_path="presign", put_auth="role", nat_per_az=False)
HELDOUT_KINDS = {"nat_inst", "s3_endpoint", "cf_oac", "bucket_allow_cf", "bucket_allow_role"}

def abstract_fact(f):
    """Remove surface features (CIDR blocks, zone names, admin addresses) to compare structure."""
    out = []
    for x in f:
        if isinstance(x, str) and re.match(r"^(cidr:)?\d+\.\d+\.\d+\.\d+/\d+$", x):
            out.append("CIDR")
        elif isinstance(x, str) and x.startswith("az-"):
            out.append("AZ")
        else:
            out.append(x)
    return tuple(out)

def jaccard(a, b):
    a, b = set(a), set(b)
    return 1 - len(a & b) / len(a | b) if a | b else 0.0

def sample_task(F, rng, train=True):
    p = B.sample_params(rng, F)
    if train:
        p.update(TRAIN_FIXED)
    t = B.build(F, p)
    return t

def deletion_flips(task):
    base = task["given"] | frozenset(task["learner"]); sp = task["spec"]; out = {}
    for e in task["learner"]:
        ix = Index(base - {e})
        out[e] = [r for r in task["reqs"] if REQS[r](ix, sp) is False]
    return out

RESOURCE_KINDS = {"vpc", "subnet", "igw", "rt", "nat_gw", "nat_inst", "sg", "instance", "role", "bucket", "rds", "alb", "tg", "lt", "ami", "asg", "cf"}

def reference_closure(blanks, learner):
    """Ownership closure: when a resource is blanked, every attribute fact it owns (fact whose subject is that resource)
    is blanked too, so no attribute is shown for a resource the learner has to create; facts of other resources that
    refer to it stay visible as named placeholders (the completion prompt names what must be created)."""
    B_ = set(blanks)
    ids = {e[1] for e in B_ if e[0] in RESOURCE_KINDS}
    for f in learner:
        if f not in B_ and len(f) > 1 and f[1] in ids:
            B_.add(f)
    return B_

def decision_signature(t):
    """Structure of the decisions a task requires, with values that are only substituted (CIDRs, zones, port numbers,
    paths, sizes, scenario) abstracted away; port translation and scaling metric are kept as decisions."""
    sp = t["spec"]; sig = set()
    for f in t["learner"]:
        sig.add(tuple("N" if isinstance(x, int) and not isinstance(x, bool) else ("PATH" if isinstance(x, str) and x.startswith("/") else
                      ("SIZE" if isinstance(x, str) and x.startswith("t3.") else x)) for x in abstract_fact(f)))
    extra = (sp["app_port"] != sp["web_port"] if "lb" in sp["features"] else None, sp["metric"] if "elastic" in sp["features"] else None)
    return (frozenset(sig), extra)

def class_pool(F, F_prev, n, seed, train=True):
    rng = random.Random(seed)
    recs = []
    for i in range(n):
        p = B.sample_params(rng, F)
        if train: p.update(TRAIN_FIXED)
        t = B.build(F, p)
        prev = B.build(F_prev, p) if F_prev is not None else None      # same parameter draw
        ok = B.verified(t)
        S, flips, nm = M.support_sets(t)
        dele = deletion_flips(t)
        learner = list(t["learner"])
        new = [e for e in learner if prev is None or e not in set(prev["learner"])]
        new_reqs = [r for r in t["reqs"] if prev is None or r not in prev["reqs"]] or list(t["reqs"])
        groups = sorted(((r, [e for e in new if e in S[r]]) for r in new_reqs), key=lambda x: (len(x[1]) == 0, len(x[1])))
        r1, g1 = next(((r, g) for r, g in groups if g), (None, new[:1]))
        L1 = reference_closure(g1, learner)                 # completion 1: one requirement's new decisions
        L2 = reference_closure(new, learner)                # completion 2: the whole class increment
        sig = {e: frozenset(dele[e]) for e in new}
        detect = [e for e in L2 if dele[e]]
        cand = [sum(1 for x in new if sig.get(x) == sig[e]) for e in new if sig.get(e)]
        base = t["given"] | frozenset(learner)
        ix2 = Index(base - L2)
        fail_L2 = sum(1 for r in t["reqs"] if REQS[r](ix2, t["spec"]) is False)
        undet = [e for e in L2 if not dele[e]]
        absL = [abstract_fact(e) for e in learner]
        sp = t["spec"]
        struct = (sp["web_port"], sp["app_port"], sp.get("db_port") if "data" in F else None,
                  sp["hc"] if "lb" in F else None, (sp["min"], sp["max"], sp["metric"]) if "elastic" in F else None, sp["itype"])
        recs.append(dict(i=i, verified=ok, n_req=len(t["reqs"]), n_elements=len(learner),
                         ei_max=max(len(s) for s in S.values()), ei_mean=sum(len(s) for s in S.values()) / len(S),
                         layers_max=max(len({LAYER[e[0]] for e in s}) for s in S.values()),
                         n_new=len(new), n_L1=len(L1), L1_req=r1, n_L2=len(L2), blank_detect=len(detect) / len(L2) if L2 else float("nan"),
                         loc_unique=(sum(1 for c in cand if c == 1) / len(cand)) if cand else float("nan"),
                         loc_cand_mean=(sum(cand) / len(cand)) if cand else float("nan"), fail_L2=fail_L2,
                         undetectable_kinds=sorted({e[0] for e in undet}),
                         struct=struct, decision=decision_signature(t), domain=sp["domain"], cidr=sp["vpc_cidr"],
                         absfacts=frozenset(absL)))
    return recs

def within_distance(recs, max_pairs=4000, seed=0):
    rng = random.Random(seed)
    pairs = list(combinations(range(len(recs)), 2))
    if len(pairs) > max_pairs: pairs = rng.sample(pairs, max_pairs)
    return sum(jaccard(recs[i]["absfacts"], recs[j]["absfacts"]) for i, j in pairs) / len(pairs)
