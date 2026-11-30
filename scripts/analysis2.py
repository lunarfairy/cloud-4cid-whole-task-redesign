
"""Consolidated analysis. Reads results/seq2/*.csv (sequence enumeration), results/items_v2.csv, forms_v2*.{csv,json}
and results/power2_*.csv, recomputes stage profiles, task-class pools, design tasks and summaries, and writes
results/numbers_v2.json plus CSV tables. Run from the package root: python scripts/analysis2.py"""
import sys, os, json, random
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from wt4cid import build as B, metrics as M, pools as PL, seq2 as S2, seqsel as SS, items as IT
from wt4cid.reqs import SKILL, LAYER, PROTECTIVE, REQ_MODEL
R = os.path.join(ROOT, "results"); SQD = os.path.join(R, "seq2")
U = frozenset(B.FEATURES); FR = U | {"resilient"}
def parse(chain):
    out, cur = [], set()
    for p in chain.split("|"):
        if p != "base": cur |= set(p.split("+"))
        out.append(frozenset(cur))
    return tuple(out)
N = {}
# ------------------------------------------------------------------ stage profiles
prep = S2.Prep(extra_sets=[FR])
INV = {v: k for k, v in prep.ids.items()}
def lay(s): return len({LAYER[INV[e][0]] for e in s})
def stage_profile(sets, labels, seq):
    hist = S2.EMPTY; prev = None; rows = []
    for lab, F in zip(labels, sets):
        info = prep.info[F]; sc = S2.stage_scores(info, hist, ("A1_full", "A2_full"))
        st = S2.stage_stats(info, prep.info[prev] if prev is not None else None, hist); S = info["S"]
        func = {r: len(s) for r, s in S.items() if r not in PROTECTIVE}; prot = {r: len(s) for r, s in S.items() if r in PROTECTIVE}
        rows.append(dict(seq=seq, stage=lab, added=("+".join(sorted(F - (prev or frozenset()))) or "base"), n_elements=len(info["learner"]),
                         n_reqs=len(S), raw=info["raw"], A1=int(sc["A1_full"]), A2=int(sc["A2_full"]), new_elements=st["new_el"],
                         new_skills=st["new_sk"], inert=st["inert"], func_peak=max(func.values()), prot_peak=max(prot.values()) if prot else 0,
                         argmax_req=max(func, key=func.get), layers=max(lay(s) for s in S.values() if s)))
        hist = S2.push(hist, info); prev = F
    return rows
st = pd.DataFrame(stage_profile(list(parse(SS.ORIG)) + [FR], ["S1", "S2", "S3", "S4"], "original")
                  + stage_profile(list(parse(SS.BLUEPRINT)) + [FR], [f"TC{i}" for i in range(1, 7)], "blueprint"))
st.to_csv(os.path.join(R, "stage_table_v2.csv"), index=False); N["stage_table"] = st.to_dict(orient="records")
SU = prep.info[U]["S"]
N["U_ei_by_req"] = {r: len(s) for r, s in SU.items()}; N["U_layers_by_req"] = {r: lay(s) for r, s in SU.items()}
t2 = B.build(frozenset({"net", "data", "ami"}), B.default_params()); S_2, fl2, _ = M.support_sets(t2)
N["orig_s2_inert"] = sorted({e[0] for e in t2["learner"] if not any(e in s for s in S_2.values())})
# held-out verification: every combination of held-out structures, 5 draws per admissible set
from itertools import combinations as _cb
_tot = _ok = 0; _rng = random.Random(5)
for F in [x for x in prep.sets]:
    for _k in range(5):
        _p = B.sample_params(_rng, F)
        for _n in range(1, len(IT.HELDOUT_OPTIONS) + 1):
            for _c in _cb(list(IT.HELDOUT_OPTIONS), _n):
                _q = dict(_p, **PL.TRAIN_FIXED); _q.update({x: IT.HELDOUT_OPTIONS[x] for x in _c})
                _tot += 1; _ok += B.verified(B.build(F, _q))
N["n_verify_heldout"] = _tot; N["n_verify_heldout_ok"] = _ok
# ------------------------------------------------------------------ sequencing
dc = SS.load("canon", SQD)
N["n_chains"] = {int(k): int(v) for k, v in dc.groupby("K").size().items()}; N["n_chains_total"] = int(len(dc)); N["n_closed_sets"] = len(prep.sets) - 1
Kst, best, fun, surv = SS.select(dc)
N["funnel"] = {int(k): {a: (int(b) if b is not None else None) for a, b in v.items()} for k, v in fun.items()}
d = SS.add_cols(dc)
N["median_peaks"] = {int(K): dict(P1=float(g.P1.median()), P2=float(g.P2.median())) for K, g in d.groupby("K")}
N["selection"] = dict(K_star=Kst, chain=best["chain"], is_blueprint=best["chain"] == SS.BLUEPRINT, ties_after_C4=best["ties_after_C4"],
                      survivors=best["n_survivors_at_K"], new_skills=int(best["peak_new_skills"]), new_elements=int(best["peak_new_elements"]),
                      inert=int(best["inert_total"]), A1=best["A1_full_profile"], A2=best["A2_full_profile"], A0=best["A0_profile"])
s5 = surv[surv.K == 5].sort_values(SS.C4_KEYS + ["chain"])
s5[["chain", "P1", "P2", "A0_profile", "A1_full_profile", "A2_full_profile"] + SS.C4_KEYS].to_csv(os.path.join(R, "c1c3_survivors_K5.csv"), index=False)
surv[["K", "chain", "P1", "P2", "A0_profile", "A1_full_profile", "A2_full_profile"] + SS.C4_KEYS].to_csv(os.path.join(R, "c1c3_survivors_all.csv"), index=False)
N["second_best"] = s5.iloc[1][["chain", "peak_new_skills", "peak_new_elements", "inert_total", "cum"]].to_dict() if len(s5) > 1 else None
dom = SS.dominance_vs(dc, SS.ORIG, 3); N["orig_dominance"] = {k: (round(float(v), 1) if isinstance(v, float) else int(v)) for k, v in dom.items()}
g3 = d[d.K == 3]; o = SS.rec_of(dc, SS.ORIG)
N["orig"] = {k: (float(o[k]) if not isinstance(o[k], str) else o[k]) for k in ["P1", "P2", "A0_peak", "peak_new_skills", "peak_new_elements", "A1_full_jump", "A2_full_jump"]}
N["orig_rank"] = {c: dict(better=round(float((g3[c] < o[c]).mean() * 100), 1), tie=round(float((g3[c] == o[c]).mean() * 100), 1),
                          worse=round(float((g3[c] > o[c]).mean() * 100), 1), min=float(g3[c].min()), median=float(g3[c].median()))
                  for c in ["P1", "P2", "peak_new_skills", "peak_new_elements", "A1_full_jump", "A2_full_jump"]}
adm = d[(d.premature == 0) & d.A0_mono.astype(bool)]
N["admissible_by_K"] = {int(k): int(v) for k, v in adm.groupby("K").size().items()}
pf = SS.pareto(adm); pf.to_csv(os.path.join(R, "pareto_admissible.csv"), index=False); N["pareto_admissible"] = pf.to_dict(orient="records")
pfu = SS.pareto(dc); pfu.to_csv(os.path.join(R, "pareto_unconstrained.csv"), index=False); N["pareto_unconstrained"] = pfu.to_dict(orient="records")
def show(lab, ch):
    r = d[d.chain == ch].iloc[0]
    return dict(baseline=lab, chain=ch, K=int(r.K), P1=float(r.P1), P2=float(r.P2), A0=r.A0_profile, A1=r.A1_full_profile, A2=r.A2_full_profile,
                new_elements=int(r.peak_new_elements), new_skills=int(r.peak_new_skills), premature=int(r.premature), mono=bool(r.A0_mono), maxstep=float(r.A0_maxstep))
b5 = adm[adm.K == 5]
BASE = [("Original stage ladder", SS.ORIG), ("Blueprint", SS.BLUEPRINT),
        ("Original with Stage 3 split (four stages)", "base|ami+data+net|elastic+lb|cdn+objid+objread+private"),
        ("Original with Stage 3 split (five stages)", "base|ami+data+net|elastic+lb|objid+objread|cdn+private"),
        ("Split, image moved to scaling class (five stages)", "base|data+net|ami+elastic+lb|objid+objread|cdn+private"),
        ("Balanced novelty (five stages)", b5.sort_values(["peak_new_elements", "P1", "P2", "chain"]).iloc[0].chain),
        ("Smallest raw-interactivity step (five stages)", b5.sort_values(["A0_maxstep", "A0_peak", "P1", "P2", "chain"]).iloc[0].chain)]
bl = pd.DataFrame([show(a, b) for a, b in BASE]); bl.to_csv(os.path.join(R, "baselines.csv"), index=False); N["baselines"] = bl.to_dict(orient="records")
# robustness: full re-optimisation per condition
def summ(df, label, group, a1="A1_full", a2="A2_full", **kw):
    K_, b_, f_, s_ = SS.select(df, a1=a1, a2=a2, **kw)
    dd = SS.add_cols(df, a1, a2); bp = dd[dd.chain == SS.BLUEPRINT].iloc[0]; og = dd[dd.chain == SS.ORIG].iloc[0]
    a5 = dd[(dd.K == 5) & (dd.premature == 0) & dd.A0_mono.astype(bool)]
    dm = SS.dominance_vs(df, SS.ORIG, 3, a1, a2)
    return dict(group=group, condition=label, K_star=K_, selected=b_["chain"] if b_ else None, same_as_blueprint=bool(b_ and b_["chain"] == SS.BLUEPRINT),
                sel_P1=float(b_["P1"]), sel_P2=float(b_["P2"]), bp_P1=float(bp.P1), bp_P2=float(bp.P2),
                regret_P1=float(bp.P1 - a5.P1.min()), regret_P2=float(bp.P2 - a5.P2.min()), bp_in_c1c3=bool((s_.chain == SS.BLUEPRINT).any()),
                survivors_by_K="/".join(str(f_[K]["after_c3"]) for K in (3, 4, 5, 6)), orig_P1=float(og.P1), orig_P2=float(og.P2),
                orig_weak_pct=round(float(dm["weak_pct"]), 1), orig_strict_pct=round(float(dm["strict_pct"]), 1))
rows = [summ(dc, "Canonical operationalisation", "Reference")]
rows += [summ(dc, "Delayed acquisition (two exposures)", "Schema acquisition", "A1_del", "A2_del"),
         summ(dc, "Partial acquisition (half credit per chunked element)", "Schema acquisition", "A1_p50", "A2_p50"),
         summ(dc, "Integrated chunks by co-occurrence cover", "Schema acquisition", "A1_full", "A2_cov")]
dp = SS.load("pair", SQD); dr = SS.load("resource", SQD)
rows += [summ(dp, "Two-error interactivity sets", "Interactivity measure"), summ(dr, "Resource grain instead of fact grain", "Interactivity measure")]
for c, lab in [("noport", "Without neighbouring-port errors"), ("noiamwild", "Without wildcard-policy errors"), ("wrongref", "With wrong-reference errors")]:
    rows.append(summ(SS.load(c, SQD), lab, "Error operators"))
for k in range(1, 9):
    rows.append(summ(SS.load(f"draw{k}", SQD), f"Parameter draw {k}", "Task parameters"))
di = SS.load("imgcheck", SQD)
rows += [summ(di, "Image-check requirement, C2 kept", "Criteria"), summ(di, "Image-check requirement, C2 dropped", "Criteria", c2=False),
         summ(dc, "C2 dropped", "Criteria", c2=False), summ(dc, "C2 and C3 before C1", "Criteria", order="constrained_first"),
         summ(dc, "C1 tolerance +1 chunk", "Criteria", tol=1), summ(dc, "C1 tolerance +2 chunks", "Criteria", tol=2),
         summ(dc, "Base task fixed as first class", "Criteria", fixed_base=True)]
rb = pd.DataFrame(rows); rb.to_csv(os.path.join(R, "seq_robustness_v2.csv"), index=False); N["robust"] = rb.to_dict(orient="records")
N["robust_summary"] = dict(n=len(rb), K5=int((rb.K_star == 5).sum()), same=int(rb.same_as_blueprint.sum()),
                           zero_regret=int(((rb.regret_P1 == 0) & (rb.regret_P2 == 0)).sum()), bp_in_c1c3=int(rb.bp_in_c1c3.sum()),
                           weak_min=float(rb.orig_weak_pct.min()), weak_max=float(rb.orig_weak_pct.max()),
                           draws_K5=int((rb[rb.group == "Task parameters"].K_star == 5).sum()),
                           draws_same=int(rb[rb.group == "Task parameters"].same_as_blueprint.sum()),
                           draws_bp_P2=sorted(set(rb[rb.group == "Task parameters"].bp_P2.astype(int))))
# ------------------------------------------------------------------ challenge themes (supplement)
themes = [("Accessing resources behind a load balancer under security constraints", 39, ["web", "db", "put"]),
          ("SDK coding for upload and retrieval", 33, ["put", "read"]), ("IAM roles for instance and bucket access", 17, ["put", "least"]),
          ("Auto scaling, scaling policies, target groups, monitoring", 13, ["elastic", "targets", "multi_az"]),
          ("Presigned URL for bucket access", 9, ["read"]), ("Private-subnet web server access through NAT", 6, ["admin", "egress"]),
          ("Query escaping and instance-to-database connection", 6, ["db"])]
th = pd.DataFrame([dict(theme=a, occ=b, reqs="+".join(c), max_ei=max(len(SU[r]) for r in c)) for a, b, c in themes])
th.to_csv(os.path.join(R, "challenge_theme_mapping.csv"), index=False)
rho = spearmanr(th.occ, th.max_ei); N["theme_spearman"] = dict(rho=round(float(rho.statistic), 2), p=round(float(rho.pvalue), 3), n=len(th))
# ------------------------------------------------------------------ skill centrality and class-by-skill matrix
classes = list(parse(SS.BLUEPRINT)) + [FR]; cnt, tot = {}, 0; mat = []
seen = set()
for k, F in enumerate(classes):
    S = prep.info[F]["S"]; used = set()
    for r, s in S.items():
        tot += 1
        ks = {SKILL[INV[e][0]] for e in s}; used |= ks
        for x in ks: cnt[x] = cnt.get(x, 0) + 1
    allk = {SKILL[e[0]] for e in prep.info[F]["learner"]}
    mat.append(dict(tc=f"TC{k+1}", skills_used=sorted(allk), new=sorted(allk - seen))); seen |= allk
N["skill_centrality"] = {k: round(v / tot, 3) for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])}; N["n_class_req_pairs"] = tot
N["class_skill_matrix"] = mat
# ------------------------------------------------------------------ pools
TC = [f"TC{i+1}" for i in range(len(classes))]; pool = []; prow = []
for k, F in enumerate(classes):
    recs = PL.class_pool(F, classes[k - 1] if k else None, 200, seed=20261105 + k)
    pool.append(recs); dd = pd.DataFrame(recs)
    held = sum(1 for r in recs for f in r["absfacts"] if f[0] in PL.HELDOUT_KINDS)
    prow.append(dict(tc=TC[k], features="+".join(sorted(F)), n=len(dd), verified=float(dd.verified.mean()), n_elements=int(dd.n_elements.iloc[0]),
                     n_reqs=int(dd.n_req.iloc[0]), ei_max=float(dd.ei_max.mean()), ei_sd=float(dd.ei_max.std()), n_struct=int(dd.struct.nunique()),
                     n_decision=int(dd.decision.nunique()), within_jaccard=round(PL.within_distance(recs), 3), n_new=float(dd.n_new.mean()),
                     L1_req=dd.L1_req.mode().iloc[0], n_L1=float(dd.n_L1.mean()), n_L2=float(dd.n_L2.mean()), blank_detect=round(float(dd.blank_detect.mean()), 3),
                     loc_unique=round(float(dd.loc_unique.mean()), 3), loc_cand=round(float(dd.loc_cand_mean.mean()), 2), fail_L2=float(dd.fail_L2.mean()),
                     undetectable=";".join(sorted({x for r in recs for x in r["undetectable_kinds"]})), heldout_facts=held))
ps = pd.DataFrame(prow); ps.to_csv(os.path.join(R, "pool_summary_v2.csv"), index=False)
def between(a, b, n=2000, seed=0):
    rng = random.Random(seed); return float(np.mean([PL.jaccard(rng.choice(a)["absfacts"], rng.choice(b)["absfacts"]) for _ in range(n)]))
N["pool"] = dict(summary=ps.to_dict(orient="records"), between_adjacent=[round(between(pool[i], pool[i + 1]), 3) for i in range(len(classes) - 1)],
                 all_verified=bool(ps.verified.eq(1).all()), n_tasks=int(ps.n.sum()), heldout_in_pools=int(ps.heldout_facts.sum()))
# ------------------------------------------------------------------ item bank and forms
N["forms"] = json.load(open(os.path.join(R, "forms_v2_summary.json")))
bank = pd.read_csv(os.path.join(R, "items_v2.csv"))
N["bank_rho_ei_layers"] = round(float(spearmanr(bank.ei, bank.layers).statistic), 2)
# ------------------------------------------------------------------ design tasks (gated scoring)
pn = dict(B.default_params(), domain="ticket resale marketplace", web_port=443, app_port=8080, db_port=5432, **PL.TRAIN_FIXED)
pf_ = dict(pn, domain="lab-equipment booking system", **IT.HELDOUT_OPTIONS)
dn, dfar = B.build(U, pn), B.build(FR, pf_); fam = B.build(FR, dict(pf_, **PL.TRAIN_FIXED))
CONSTR = ["egress_ha", "storage_endpoint", "edge_only_reads"]
def sc(t, facts):
    s = B.score(t, facts); det = s["detail"]
    return dict(score=round(s["score"], 3), met=s["met"], n=s["n"], constraints=sum(1 for r in CONSTR if det.get(r) is True), critical=s["critical_failures"])
N["design_tasks"] = dict(
    near=dict(n_reqs=len(dn["reqs"]), n_elements=len(dn["learner"]), verified=B.verified(dn), empty=sc(dn, dn["given"])),
    far=dict(n_reqs=len(dfar["reqs"]), n_elements=len(dfar["learner"]), verified=B.verified(dfar), constraints=CONSTR,
             reference=sc(dfar, dfar["given"] | frozenset(dfar["learner"])), familiar=sc(dfar, fam["given"] | frozenset(fam["learner"])), empty=sc(dfar, dfar["given"])))
# ------------------------------------------------------------------ power
if not os.path.exists(os.path.join(R, "power2_mdes.csv")) or not os.path.exists(os.path.join(R, "power2_grid.csv")):
    json.dump(N, open(os.path.join(R, "numbers_v2.json"), "w"), indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)); print("power files missing; partial"); sys.exit(0)
g = pd.read_csv(os.path.join(R, "power2_grid.csv")); rbp = pd.read_csv(os.path.join(R, "power2_robust.csv")); md = pd.read_csv(os.path.join(R, "power2_mdes.csv"))
alt = g[g.scenario == "alt"]; nn = g[g.scenario == "near_null"]; gn = g[g.scenario == "global_null"]
def cell(J, icc, dl, col="rej_near"):
    x = alt[(alt.J == J) & (np.isclose(alt.icc, icc)) & (np.isclose(alt.delta, dl))]; return round(float(x[col].iloc[0]), 3)
N["power"] = dict(
    fwer_global=[round(float(gn.rej_any.min()), 3), round(float(gn.rej_any.max()), 3)],
    far_gated_global=[round(float(gn.rej_far_gated.min()), 3), round(float(gn.rej_far_gated.max()), 3)],
    near_type1_one_null=[round(float(nn.rej_near.min()), 3), round(float(nn.rej_near.max()), 3)],
    mcse_max=round(float(alt.rej_near_mcse.max()), 3),
    cells={f"J{J}_icc{icc}_d{dl}": dict(near=cell(J, icc, dl), design=cell(J, icc, dl, "rej_design"), both=cell(J, icc, dl, "rej_both"),
                                       far=cell(J, icc, dl, "rej_far_gated")) for J in (16, 24, 32, 40, 48) for icc in (0.05, 0.15, 0.25) for dl in (0.2, 0.3, 0.4)},
    robust=rbp.to_dict(orient="records"), mdes=md.to_dict(orient="records"),
    bias_max=round(float(max(abs(g.bias_vs_complete_near).max(), abs(g.bias_vs_complete_design).max())), 3))
N["near_type1_mean"] = round(float(nn.rej_near.mean()), 3)
json.dump(N, open(os.path.join(R, "numbers_v2.json"), "w"), indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
print("ok", len(N))
