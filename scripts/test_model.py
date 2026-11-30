
"""Semantic unit tests and reference-solution verification for the executable model.
Run from package root: python scripts/test_model.py"""
import os, sys, random, itertools
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from wt4cid import build as B
from wt4cid.model import Index
from wt4cid.reqs import REQS
def ev(task, facts):
    ix = Index(facts); return {r: REQS[r](ix, task["spec"]) for r in REQS}
from wt4cid.model import monthly_cost
t = B.build({"net", "data", "objid", "objread", "lb", "private", "ami"}); base = t["given"] | frozenset(t["learner"])
T = []
f1 = base - {("route", "rtpriv", "0.0.0.0/0", "nat1")}; e1 = ev(t, f1)
T += [("no NAT route: private egress fails", e1["egress"] is False), ("no NAT route: upload via role fails", e1["put"] is False)]
f2 = (base - {("ingress", "sgweb", "tcp", 80, "sg:sgalb")}) | {("ingress", "sgweb", "tcp", 80, "cidr:0.0.0.0/0")}; e2 = ev(t, f2)
T += [("private server with world-open firewall stays private", e2["web_private"] is True), ("load balancer still reaches it", e2["web"] is True)]
f3 = (f2 - {("instance", "web1", "privA", False, "web")}) | {("instance", "web1", "pubA", True, "web")}
T += [("same server in public subnet with public address is exposed", ev(t, f3)["web_private"] is False)]
f4 = (base - {("allow", "rweb", "s3:PutObject", "b1/*")}) | {("allow", "rweb", "s3:*", "b1/*")}
T += [("wildcard action violates least privilege", ev(t, f4)["least"] is False), ("wildcard action still permits upload", ev(t, f4)["put"] is True)]
T += [("load balancer in one zone is invalid", ev(t, base - {("alb_subnet", "alb1", "pubB")})["web"] is False)]
f6 = (base - {("rds", "db1", False, False, 3306)}) | {("rds", "db1", True, False, 3306)}
T += [("publicly accessible flag in private subnets keeps database private", ev(t, f6)["db_private"] is True)]
f7 = (base - {("tg", "tg1", 80, "/health")}) | {("tg", "tg1", 80, "/wrong")}
T += [("wrong health-check path makes targets unhealthy", ev(t, f7)["targets"] is False)]
pn = B.default_params(); pn["nat"] = "inst"; tn = B.build({"net", "lb", "private"}, pn); bn = tn["given"] | frozenset(tn["learner"])
fn = (bn - {("nat_inst", "nat1", "pubA", True)}) | {("nat_inst", "nat1", "pubA", False)}
T += [("NAT instance with source/destination check breaks egress", ev(tn, fn)["egress"] is False)]
f9 = (base - {("ingress", "sgbast", "tcp", 22, "cidr:203.0.113.10/32")}) | {("ingress", "sgbast", "tcp", 22, "cidr:0.0.0.0/0")}
T += [("bastion open to world violates SSH closure", ev(t, f9)["ssh_closed"] is False), ("admin access still works", ev(t, f9)["admin"] is True)]
pe = B.default_params(); pe["s3_path"] = "endpoint"; te = B.build({"net", "lb", "private", "objid"}, pe); be = te["given"] | frozenset(te["learner"])
e10 = ev(te, be - {("route", "rtpriv", "0.0.0.0/0", "nat1")})
T += [("gateway endpoint gives storage access without NAT", e10["put"] is True), ("gateway endpoint gives no internet egress", e10["egress"] is False)]

# ---- additional semantic tests (elasticity, pricing, brief constraints, protective checks) ----
tU = B.build(set(B.FEATURES)); bU = tU["given"] | frozenset(tU["learner"]); asg = [f for f in bU if f[0] == "asg"][0]
e = ev(tU, (bU - {asg}) | {("asg", asg[1], asg[2], 1, 1)})
T += [("scaling group capped at one instance fails two-zone requirement", e["multi_az"] is False)]
e = ev(tU, (bU - {asg}) | {("asg", asg[1], asg[2], 2, 2)})
T += [("fixed capacity two keeps zones but fails elasticity", e["multi_az"] is True and e["elastic"] is False)]
T += [("NAT instance is priced", monthly_cost(Index(bn)) > monthly_cost(Index(bn - {("nat_inst", "nat1", "pubA", True)})))]
pf = dict(B.default_params(), nat="inst", s3_path="endpoint", read_path="oac", put_auth="bucket", nat_per_az=True)
dfar = B.build(set(B.FEATURES) | {"resilient"}, pf)
T += [("empty submission earns no design-task credit", B.score(dfar, dfar["given"])["met"] == 0)]
fam = B.build(set(B.FEATURES) | {"resilient"}, dict(B.default_params(), nat="gw", s3_path="nat", read_path="presign", put_auth="role", nat_per_az=False))
sc = B.score(dfar, fam["given"] | frozenset(fam["learner"]))
T += [("familiar configuration fails the held-out brief constraints", all(sc["detail"][r] is False for r in ("egress_ha", "storage_endpoint", "edge_only_reads")))]
bf = dfar["given"] | frozenset(dfar["learner"])
T += [("bucket policy alone authorises the role to upload", ev(dfar, bf)["put"] is True and not any(f[0] == "allow" and f[2] == "s3:PutObject" for f in bf))]
rr = [f for f in bf if f[0] == "route" and f[1] == "rtprivB"][0]
T += [("cross-zone NAT route keeps egress but breaks per-zone egress", (lambda x: x["egress"] is True and x["egress_ha"] is False)(ev(dfar, (bf - {rr}) | {(rr[0], rr[1], rr[2], "nat1")})))]
f_ex = (base - {("allow", "rweb", "s3:PutObject", "b1/*")}) | {("allow", "rweb", "s3:DeleteObject", "b1/*"), ("allow", "rweb", "s3:PutObject", "b1/*")}
T += [("unneeded explicit action violates least privilege", ev(t, f_ex)["least"] is False)]
t1 = B.build(set()); b1 = t1["given"] | frozenset(t1["learner"]); r22 = [f for f in b1 if f[0] == "ingress" and f[3] == 22][0]
T += [("SSH widened beyond the admin range is detected for any internet source", ev(t1, (b1 - {r22}) | {(r22[0], r22[1], r22[2], 22, "cidr:203.0.0.0/8")})["ssh_closed"] is False)]
pv = B.build({"net", "data"}); bv = pv["given"] | frozenset(pv["learner"])
T += [("unassociated private subnet uses the main table and stays private", ev(pv, bv - {("assoc", "privA", "rtpriv")})["db_private"] is True)]
N_V2 = 10
for name, ok in T[:-N_V2]: print("PASS" if ok else "FAIL", name)
print("--- additional semantic tests ---")
for name, ok in T[-N_V2:]: print("PASS" if ok else "FAIL", name)
U = list(B.FEATURES); sets = [c for n in range(len(U) + 1) for c in itertools.combinations(U, n) if B.closed(c)]
sets.append(tuple(U) + ("resilient",))
rng = random.Random(20261105); fails = 0; n = 0
for F in sets:
    for rep in range(20):
        task = B.build(F, B.sample_params(rng, F) if rep else None); n += 1
        if not B.verified(task): fails += 1
print(f"semantic tests passed: {sum(ok for _, ok in T)}/{len(T)}")
print(f"reference solutions verified: {n - fails}/{n} ({len(sets)} feature sets x 20 parameter draws)")
