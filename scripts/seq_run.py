
"""Run one sequencing condition (or a shard of it). Usage: python scripts/seq_run.py COND SHARD NSHARDS
Conditions: canon, pair, draw1..draw8, noport, noiamwild, wrongref, resource, imgcheck."""
import os, sys, csv, random
COND, SHARD, NSH = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
if COND in ("noport", "noiamwild", "wrongref"):
    os.environ["WT4CID_MUT"] = COND
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from wt4cid import build as B, seq2 as S2
U = frozenset(B.FEATURES)
params, support, grain = None, "single", "fact"
variants = ("A1_full", "A2_full")
if COND == "canon":
    variants = ("A1_full", "A2_full", "A1_del", "A2_del", "A1_p50", "A2_p50", "A2_cov")
elif COND == "pair":
    support = "pair"
elif COND.startswith("draw"):
    params = dict(B.sample_params(random.Random(int(COND[4:])), U), slack=0.05)
elif COND == "resource":
    grain = "resource"
elif COND == "imgcheck":
    params = dict(B.default_params(), image_check=True)
prep = S2.Prep(params=params, support=support, grain=grain)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "seq2", f"{COND}_s{SHARD}.csv")
os.makedirs(os.path.dirname(out), exist_ok=True)
fh = open(out, "w", newline=""); w = None
def emit(rec):
    global w
    if w is None:
        w = csv.DictWriter(fh, fieldnames=list(rec.keys())); w.writeheader()
    w.writerow(rec)
S2.enumerate_chains(prep, Ks=(3, 4, 5, 6), variants=variants, first_filter=lambda i, c: i % NSH == SHARD, emit=emit)
fh.close(); print("done", COND, SHARD)
