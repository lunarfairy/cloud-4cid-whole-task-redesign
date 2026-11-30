
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pandas as pd
from wt4cid import power2 as P
part = sys.argv[1]; out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
rows = []
if part == "grid":
    i = 0
    for J in (16, 24, 32, 40, 48):
        for icc in (0.05, 0.15, 0.25):
            for d in (0.20, 0.30, 0.40):
                for scen, eff in (("alt", (d, d, 0.6 * d)), ("near_null", (0.0, d, 0.6 * d))):
                    r = P.simulate(J=J, eff=eff, icc=icc, reps=2000, seed=1000 + i); i += 1
                    rows.append(dict(J=J, icc=icc, delta=d, scenario=scen, **r))
        r = P.simulate(J=J, eff=(0, 0, 0), icc=0.15, reps=4000, seed=5000 + J)
        rows.append(dict(J=J, icc=0.15, delta=0.0, scenario="global_null", **r))
    pd.DataFrame(rows).to_csv(os.path.join(out, "power2_grid.csv"), index=False)
elif part == "robust":
    base = dict(J=40, eff=(0.30, 0.30, 0.18), icc=0.15, reps=2000)
    conds = [("reference", {}), ("attrition_20", dict(attr=0.20)), ("differential_attrition", dict(attr=0.15, diff_attr=0.10, mnar=0.05)),
             ("class_loss_10pct", dict(class_loss=0.10)), ("effect_heterogeneity", dict(tau_sd=0.15)),
             ("strata_ignored", dict(use_strata=False)), ("small_classes", dict(m_range=(10, 18))),
             ("weak_outcome_link", dict(lam=0.6)), ("short_forms", dict(n_near=8, n_far=6, n_pre=8)),
             ("far_null", dict(eff=(0.30, 0.30, 0.0))), ("design_null", dict(eff=(0.30, 0.0, 0.18)))]
    for k, (name, kw) in enumerate(conds):
        a = dict(base); a.update(kw); r = P.simulate(seed=7000 + k, **a)
        rows.append(dict(condition=name, **{k_: (str(v) if isinstance(v, tuple) else v) for k_, v in kw.items()}, **r))
    pd.DataFrame(rows).to_csv(os.path.join(out, "power2_robust.csv"), index=False)
elif part == "mdes":
    deltas = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]
    for J in (16, 24, 32, 40, 48):
        for icc in (0.05, 0.15, 0.25):
            m, pw = P.mdes_curve(J, icc, deltas, reps=1000, seed=9000 + J * 10 + int(icc * 100))
            md, pwd = P.mdes_curve(J, icc, deltas, reps=1000, seed=9500 + J * 10 + int(icc * 100), target="rej_both")
            rows.append(dict(J=J, icc=icc, mdes_near_holm=m, mdes_both=md, curve_near=json.dumps(pw), curve_both=json.dumps(pwd)))
    pd.DataFrame(rows).to_csv(os.path.join(out, "power2_mdes.csv"), index=False)
print("done", part)
