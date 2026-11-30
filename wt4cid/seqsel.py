
"""Selection of the task-class sequence under criteria C1-C5 and robustness re-optimisation."""
import glob, os
import numpy as np, pandas as pd

ORIG = "base|ami+data+net|cdn+elastic+lb+objid+objread+private"
BLUEPRINT = "base|lb+objid|data+net|ami+elastic|cdn+objread+private"
C4_KEYS = ["peak_new_skills", "peak_new_elements", "inert_total", "cum"]

def load(cond, root):
    fs = sorted(glob.glob(os.path.join(root, f"{cond}_s*.csv")) + glob.glob(os.path.join(root, f"{cond}_s*.csv.gz")))
    df = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    assert not df.duplicated(["K", "chain"]).any()
    return df

def prof(s):
    return [float(x) for x in str(s).split("-")]

def add_cols(df, a1="A1_full", a2="A2_full"):
    df = df.copy()
    df["P1"] = df[a1 + "_peak"]; df["P2"] = df[a2 + "_peak"]; df["cum"] = df[a1 + "_sum"] + df[a2 + "_sum"]
    df["A0_maxstep"] = df.A0_profile.apply(lambda s: max(b - a for a, b in zip([0] + prof(s), prof(s))))
    return df

def select(df, a1="A1_full", a2="A2_full", c2=True, c3=True, tol=0, fixed_base=False, order="joint_first", Ks=(3, 4, 5, 6)):
    """Returns (K*, best record, funnel by K, survivors after C1-C3 at all K).
    order='joint_first': C1 over all chains of length K, then C2, C3 (paper's ordering);
    order='constrained_first': C2, C3 applied first, then the joint minimum within the admissible set."""
    d = add_cols(df, a1, a2)
    if fixed_base: d = d[d.first_base.astype(bool)]
    funnel, surv = {}, []
    for K in Ks:
        g = d[d.K == K]
        if len(g) == 0: continue
        f = dict(total=len(g), P1_min=int(g.P1.min()), P2_min=int(g.P2.min()))
        if order == "constrained_first":
            h = g
            if c2: h = h[h.premature == 0]
            if c3: h = h[h.A0_mono.astype(bool)]
            f["admissible"] = len(h)
            j = h[(h.P1 <= h.P1.min() + tol) & (h.P2 <= h.P2.min() + tol)] if len(h) else h
            f.update(joint=len(j), after_c2=len(j), after_c3=len(j), P1_min_adm=int(h.P1.min()) if len(h) else None,
                     P2_min_adm=int(h.P2.min()) if len(h) else None)
            c = j
        else:
            j = g[(g.P1 <= f["P1_min"] + tol) & (g.P2 <= f["P2_min"] + tol)]
            c = j[j.premature == 0] if c2 else j
            f.update(joint=len(j), after_c2=len(c))
            c = c[c.A0_mono.astype(bool)] if c3 else c
            f["after_c3"] = len(c)
        surv.append(c.assign(K_=K))
        funnel[K] = f
    S = pd.concat(surv) if surv else d.iloc[:0]
    nonempty = [K for K in Ks if K in funnel and funnel[K]["after_c3"] > 0]
    if not nonempty:
        return None, None, funnel, S
    Kst = min(nonempty)
    c = S[S.K == Kst].sort_values(C4_KEYS + ["chain"])
    best = c.iloc[0].to_dict()
    best["ties_after_C4"] = int((c[C4_KEYS] == c.iloc[0][C4_KEYS]).all(1).sum())
    best["n_survivors_at_K"] = len(c)
    return Kst, best, funnel, S

def rec_of(df, chain, a1="A1_full", a2="A2_full"):
    d = add_cols(df[df.chain == chain], a1, a2)
    return d.iloc[0].to_dict() if len(d) else None

def pareto(df, a1="A1_full", a2="A2_full", K=None):
    d = add_cols(df, a1, a2)
    if K is not None: d = d[d.K == K]
    pts = d.groupby(["K", "P1", "P2"]).size().reset_index(name="n")
    front = []
    for _, r in pts.iterrows():
        dom = ((pts.K <= r.K) & (pts.P1 <= r.P1) & (pts.P2 <= r.P2) & ((pts.K < r.K) | (pts.P1 < r.P1) | (pts.P2 < r.P2))).any()
        if not dom: front.append(r.to_dict())
    return pd.DataFrame(front).sort_values(["K", "P1", "P2"])

def dominance_vs(df, chain, K, a1="A1_full", a2="A2_full"):
    d = add_cols(df[df.K == K], a1, a2); o = rec_of(df, chain, a1, a2)
    weak = (d.P1 <= o["P1"]) & (d.P2 <= o["P2"]) & ((d.P1 < o["P1"]) | (d.P2 < o["P2"]))
    strict = (d.P1 < o["P1"]) & (d.P2 < o["P2"])
    tie = (d.P1 == o["P1"]) & (d.P2 == o["P2"])
    worse_both = (d.P1 >= o["P1"]) & (d.P2 >= o["P2"]) & ~tie
    trade = ~(weak | tie | worse_both)
    n = len(d)
    return dict(n=n, weak=int(weak.sum()), strict=int(strict.sum()), tie=int(tie.sum() - 1), tradeoff=int(trade.sum()),
                dominated_by_orig=int(worse_both.sum()), weak_pct=100 * weak.mean(), strict_pct=100 * strict.mean())
