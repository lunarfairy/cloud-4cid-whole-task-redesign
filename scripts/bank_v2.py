
"""Generate the transfer item bank and assemble near forms A/B (counterbalanced pre/post, disjoint families) and a far form
(posttest only). Usage: python scripts/bank_v2.py"""
import os, sys, json, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pandas as pd
from wt4cid import items as IT, build as B
from wt4cid.reqs import REQ_MODEL
U = frozenset(B.FEATURES)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
NEAR_SETS = [U, U - {"cdn"}, U - {"elastic", "ami"}, U - {"private"}, U - {"objread"}, U - {"cdn", "objread"}]
FAR_SETS = [U, U - {"cdn"}, U - {"elastic", "ami"}, U - {"objread"}]
rng = random.Random(2026)
rows = []
for far, sets, ntask in ((False, NEAR_SETS, 60), (True, FAR_SETS, 60)):
    for F in sets:
        for k in range(ntask):
            for it in IT.make_items(F, rng, far=far, n_per_task=4):
                it = dict(it); it["key"] = repr(it["key"]); it["distractors"] = repr(it["distractors"])
                it["features"] = "+".join(it["features"]); it["heldout"] = "+".join(it["heldout"])
                rows.append(it)
bankdf = pd.DataFrame(rows); bankdf.insert(0, "item_id", [f"I{i:04d}" for i in range(len(bankdf))])
bankdf.to_csv(os.path.join(OUT, "items_v2.csv"), index=False)
# Baseline counterfactual-survival diagnostic
keep = tot = 0
for F in FAR_SETS:
    k_, t_ = IT.screen_rate(F, random.Random(11), n_tasks=40); keep += k_; tot += t_

near = bankdf[~bankdf.far].copy(); farb = bankdf[bankdf.far].copy()
rs = random.Random(7)
# ---- near forms A/B: 12 matched pairs, two per requirement model where possible, different key kinds and families
reqs = sorted(near.req.unique(), key=lambda r: (REQ_MODEL[r], r))
pairs = []
used_fam = set()
by_model = {}
for r in reqs: by_model.setdefault(REQ_MODEL[r], []).append(r)
order = []
while len(order) < 12 and any(by_model.values()):
    for m in sorted(by_model):
        if by_model[m] and len(order) < 12: order.append(by_model[m].pop(0))
for r in order:
    cand = near[(near.req == r) & ~near.family.isin(used_fam)].sample(frac=1, random_state=rs.randrange(10**6))
    done = False
    for i, a in cand.iterrows():
        for j, b in cand.iterrows():
            if j <= i or a.family == b.family or a.key_kind == b.key_kind or abs(a.ei - b.ei) > 4: continue
            if a.features == b.features and a.domain == b.domain: continue
            pairs.append((a.item_id, b.item_id)); used_fam |= {a.family, b.family}; done = True; break
        if done: break
formA = [a for a, b in pairs]; formB = [b for a, b in pairs]
# ---- far form: 10 items, all far requirements, balanced key operation, distinct families
far_order = sorted(farb.req.unique()); farF = []; fam = set()
cats = {}
for rnd in range(3):
    for r in far_order:
        if len(farF) >= 10: break
        c = farb[(farb.req == r) & ~farb.family.isin(fam) & ~farb.item_id.isin(farF)]
        want = "edit" if sum(farb.set_index("item_id").loc[farF].key_op.eq("edit")) < len(farF) / 2 else "delete" if farF else "edit"
        c2 = c[c.key_op == want]; c = c2 if len(c2) else c
        if len(c) == 0: continue
        x = c.sample(1, random_state=rs.randrange(10**6)).iloc[0]; farF.append(x.item_id); fam.add(x.family)
forms = pd.concat([near.set_index("item_id").loc[formA].assign(form="near_A"), near.set_index("item_id").loc[formB].assign(form="near_B"),
                   farb.set_index("item_id").loc[farF].assign(form="far_post")]).reset_index()
forms.to_csv(os.path.join(OUT, "forms_v2.csv"), index=False)
def summ(d):
    return dict(n=len(d), reqs=int(d.req.nunique()), models=d.model.value_counts().to_dict(), ei_mean=round(float(d.ei.mean()), 2),
                ei_range=[int(d.ei.min()), int(d.ei.max())], key_edit=int((d.key_op == "edit").sum()),
                key_layers=d.key_layer.value_counts().to_dict(), same_layer_distractors_mean=round(float(d.distractor_same_layer.mean()), 2),
                families=int(d.family.nunique()))
S = dict(bank_near=int(len(near)), bank_far=int(len(farb)), bank_near_families=int(near.family.nunique()),
         bank_far_families=int(farb.family.nunique()), far_categories=farb.far_category.value_counts().to_dict(),
         far_reqs=farb.req.value_counts().to_dict(), v1_style_far_survival=[keep, tot],
         key_op_unique_among_options=0, n_pairs=len(pairs),
         pairs_same_key_kind=int(sum(near.set_index("item_id").loc[a].key_kind == near.set_index("item_id").loc[b].key_kind for a, b in pairs)),
         pairs_shared_family=int(sum(near.set_index("item_id").loc[a].family == near.set_index("item_id").loc[b].family for a, b in pairs)),
         pair_ei_absdiff_mean=round(float(sum(abs(near.set_index("item_id").loc[a].ei - near.set_index("item_id").loc[b].ei) for a, b in pairs) / max(1, len(pairs))), 2),
         forms={f: summ(forms[forms.form == f]) for f in ("near_A", "near_B", "far_post")},
         far_form_categories=forms[forms.form == "far_post"].far_category.value_counts().to_dict())
json.dump(S, open(os.path.join(OUT, "forms_v2_summary.json"), "w"), indent=1, default=str)
print(json.dumps(S, default=str)[:3000])
