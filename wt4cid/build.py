
"""Parametric whole-task builder: features x parameters -> (given facts, learner elements, requirements, spec)."""
import random
from .model import Index, monthly_cost
from .reqs import REQS

FEATURES = ["net", "data", "objid", "objread", "lb", "private", "ami", "elastic", "cdn"]
REDESIGN = "resilient"
PREREQ = {"data": {"net"}, "objread": {"objid"}, "private": {"net", "lb"}, "elastic": {"lb", "ami"}, "cdn": {"lb"}, "resilient": {"data", "elastic"}}
FEATURE_LABEL = {"net": "custom network", "data": "private managed database", "objid": "identity-based object storage",
                 "objread": "signed object retrieval", "lb": "load balancer", "private": "private application tier",
                 "ami": "golden image and launch template", "elastic": "auto scaling across zones", "cdn": "content delivery network", "resilient": "multi-zone data tier (redesign)"}

DOMAINS = ["photo-sharing site", "event registration portal", "recipe archive", "IoT telemetry dashboard",
           "student club noticeboard", "document upload service", "small online shop", "conference abstract portal"]

def closed(F):
    return all(PREREQ.get(f, set()) <= set(F) for f in F)

def default_params():
    return dict(web_port=80, app_port=80, db_port=3306, nat="gw", s3_path="nat", itype="t3.micro",
                admin_cidr="203.0.113.10/32", vpc_cidr="10.0.0.0/16", azs=("az-a", "az-b"), slack=0.05,
                domain=DOMAINS[0], hc="/health", min=2, max=6, metric="cpu", read_path="presign",
                put_auth="role", nat_per_az=False)

def sample_params(rng, F):
    p = default_params()
    p["web_port"] = rng.choice([80, 443])
    p["app_port"] = rng.choice([p["web_port"], 8080]) if "lb" in F else p["web_port"]
    p["db_port"] = rng.choice([3306, 5432])
    p["nat"] = rng.choice(["gw", "inst"])
    p["s3_path"] = rng.choice(["nat", "endpoint"])
    p["itype"] = rng.choice(["t3.micro", "t3.small"])
    a, b = rng.randrange(1, 250), rng.choice([10, 172, 192])
    p["vpc_cidr"] = {10: f"10.{a}.0.0/16", 172: f"172.{16 + a % 16}.0.0/16", 192: "192.168.0.0/16"}[b]
    p["admin_cidr"] = rng.choice(["203.0.113.10/32", "203.0.113.0/28", "198.18.4.0/24"])
    p["azs"] = tuple(rng.sample(["az-a", "az-b", "az-c"], 2))
    p["domain"] = rng.choice(DOMAINS)
    p["hc"] = rng.choice(["/health", "/status", "/"])
    p["min"] = rng.choice([2, 2, 3]); p["max"] = p["min"] + rng.choice([2, 4, 6])
    p["metric"] = rng.choice(["cpu", "requests"])
    p["read_path"] = "presign"
    p["put_auth"] = "role"
    p["nat_per_az"] = False
    return p

def _sub(cidr, k):
    base = cidr.split("/")[0].split(".")
    if cidr.startswith("192.168"):
        return f"192.168.{k}.0/24"
    return f"{base[0]}.{base[1]}.{k}.0/24"

def build(F, p=None, given_net_default=True):
    """Return dict(given, learner, reqs, spec). F: iterable of features."""
    F = set(F); p = dict(p or default_params())
    assert closed(F), F
    G, L = [], []          # given facts, learner elements
    net = L if "net" in F else G
    az1, az2 = p["azs"]
    if "net" in F:
        vc = p["vpc_cidr"]
    else:
        vc = "172.31.0.0/16"   # default VPC (given)
    net += [("vpc", "vpc1", vc), ("subnet", "pubA", "vpc1", _sub(vc, 1), az1),
            ("igw", "igw1", "vpc1"), ("rt", "rtpub", "vpc1"), ("route", "rtpub", "0.0.0.0/0", "igw1"),
            ("assoc", "pubA", "rtpub")]
    if "lb" in F or "net" not in F:
        net += [("subnet", "pubB", "vpc1", _sub(vc, 2), az2), ("assoc", "pubB", "rtpub")]
    if "net" not in F:
        G += [("rt_main", "vpc1", "rtpub")]      # provider default VPC: the main route table carries the internet route
    need_priv = ("data" in F) or ("private" in F)
    priv = "private" in F
    per_az = bool(p.get("nat_per_az")) and priv
    if need_priv:
        L += [("subnet", "privA", "vpc1", _sub(vc, 11), az1), ("subnet", "privB", "vpc1", _sub(vc, 12), az2)]
        if per_az:
            L += [("rt", "rtprivA", "vpc1"), ("rt", "rtprivB", "vpc1"), ("assoc", "privA", "rtprivA"), ("assoc", "privB", "rtprivB")]
        else:
            L += [("rt", "rtpriv", "vpc1"), ("assoc", "privA", "rtpriv"), ("assoc", "privB", "rtpriv")]
    if priv:
        nats = [("nat1", "pubA")] + ([("nat2", "pubB")] if per_az else [])
        for nid, nsub in nats:
            if p["nat"] == "gw":
                L += [("nat_gw", nid, nsub)]
            else:
                L += [("nat_inst", nid, nsub, True), ("inst_sg", nid, "sgnat")]
        if p["nat"] != "gw":
            L += [("sg", "sgnat", "vpc1"), ("ingress", "sgnat", "all", None, f"cidr:{vc}")]
        if per_az:
            L += [("route", "rtprivA", "0.0.0.0/0", "nat1"), ("route", "rtprivB", "0.0.0.0/0", "nat2")]
        else:
            L += [("route", "rtpriv", "0.0.0.0/0", "nat1")]
    lb = "lb" in F
    wp, ap = p["web_port"], (p["app_port"] if lb else p["web_port"])
    # security groups
    L += [("sg", "sgweb", "vpc1")]
    L += [("ingress", "sgweb", "tcp", ap, "sg:sgalb" if lb else "cidr:0.0.0.0/0")]
    L += [("ingress", "sgweb", "tcp", 22, "sg:sgbast" if priv else f"cidr:{p['admin_cidr']}")]
    if priv:
        L += [("sg", "sgbast", "vpc1"), ("ingress", "sgbast", "tcp", 22, f"cidr:{p['admin_cidr']}"),
              ("instance", "bastion", "pubA", True, "bastion"), ("inst_sg", "bastion", "sgbast"), ("itype", "bastion", "t3.micro")]
    web_subnets = ["privA", "privB"] if priv else ["pubA", "pubB"]
    elastic = "elastic" in F
    owners = []
    if "ami" in F:
        L += [("ami", "ami1"), ("lt", "lt1", "ami1"), ("lt_sg", "lt1", "sgweb"), ("itype", "lt1", p["itype"])]
    if elastic:
        L += [("asg", "asg1", "lt1", p["min"], p["max"]), ("asg_subnet", "asg1", web_subnets[0]),
              ("asg_subnet", "asg1", web_subnets[1]), ("asg_tg", "asg1", "tg1"), ("scale_policy", "asg1", p["metric"])]
        if not priv: L += [("lt_public", "lt1")]
        owners = ["ami1"]
    else:
        L += [("instance", "web1", web_subnets[0], not priv, "web"), ("inst_sg", "web1", "sgweb"), ("itype", "web1", p["itype"])]
        owners = ["web1"]
    for o in owners:
        L += [("serves", o, ap)]
        if lb: L += [("health", o, p["hc"])]
    if "ami" in F and not elastic:
        # golden image baked from the running server: app facts duplicated onto the image
        L += [("serves", "ami1", ap)]
    if lb:
        L += [("sg", "sgalb", "vpc1"), ("ingress", "sgalb", "tcp", wp, "cidr:0.0.0.0/0"),
              ("alb", "alb1", "internet-facing"), ("alb_subnet", "alb1", "pubA"), ("alb_subnet", "alb1", "pubB"),
              ("alb_sg", "alb1", "sgalb"), ("listener", "alb1", wp, "tg1"), ("tg", "tg1", ap, p["hc"])]
        if not elastic:
            L += [("tg_target", "tg1", "web1")]
    if "data" in F:
        L += [("rds", "db1", False, "resilient" in F, p["db_port"]), ("db_subnet", "db1", "privA"), ("db_subnet", "db1", "privB"),
              ("sg", "sgdb", "vpc1"), ("ingress", "sgdb", "tcp", p["db_port"], "sg:sgweb"), ("rds_sg", "db1", "sgdb")]
        for o in owners: L += [("app_db", o, "db1")]
    if "objid" in F:
        L += [("bucket", "b1", True), ("role", "rweb", "ec2")]
        if p.get("put_auth", "role") == "bucket":   # held-out identity structure: resource-based bucket policy
            L += [("bucket_allow_role", "b1", "rweb", "s3:PutObject")]
        else:
            L += [("allow", "rweb", "s3:PutObject", "b1/*")]
        if elastic: L += [("lt_profile", "lt1", "rweb")]
        else: L += [("profile", "web1", "rweb")]
        for o in owners: L += [("app_put", o, "b1")]
        if priv and p["s3_path"] == "endpoint":
            L += [("s3_endpoint", "vpc1")]
    if "objread" in F:
        if p.get("read_path", "presign") == "oac" and "cdn" in F:
            L += [("cf", "cf2", "b1"), ("cf_oac", "cf2", "b1"), ("bucket_allow_cf", "b1", "cf2")]
        else:
            if p.get("put_auth", "role") == "bucket":
                L += [("bucket_allow_role", "b1", "rweb", "s3:GetObject")]
            else:
                L += [("allow", "rweb", "s3:GetObject", "b1/*")]
            for o in owners: L += [("app_presign", o, "b1")]
    if "cdn" in F:
        L += [("cf", "cf1", "alb1")]
    if "ami" in F and "objid" in F and not elastic:
        pass
    entry = "cf" if "cdn" in F else ("alb" if lb else "instance")
    spec = dict(p, entry=entry, bucket="b1", features=sorted(F))
    reqs = ["web", "admin", "ssh_closed", "cost"]
    if lb: reqs += ["targets"]
    if priv: reqs += ["web_private", "egress"]
    if "data" in F: reqs += ["db", "db_private"] + (["db_ha"] if "resilient" in F else [])
    if "objid" in F: reqs += ["put", "least"]
    if "objread" in F: reqs += ["read"]
    # Brief constraints that require held-out structures (absent from all training configurations)
    if per_az: reqs += ["egress_ha"]
    if priv and "objid" in F and p.get("s3_path") == "endpoint": reqs += ["storage_endpoint"]
    if "objread" in F and "cdn" in F and p.get("read_path") == "oac": reqs += ["edge_only_reads"]
    if p.get("image_check") and "ami" in F and "elastic" not in F: reqs += ["image"]   # C2 sensitivity only
    if elastic: reqs += ["multi_az", "elastic"]
    facts = frozenset(G + L)
    spec["budget"] = round(monthly_cost(Index(facts)) * (1 + p["slack"]), 2)
    assert len(set(L)) == len(L), "duplicate learner element"
    return dict(given=frozenset(G), learner=tuple(L), reqs=reqs, spec=spec)

def evaluate(task, facts=None):
    facts = facts if facts is not None else (task["given"] | frozenset(task["learner"]))
    ix = Index(facts)
    return {r: REQS[r](ix, task["spec"]) for r in task["reqs"]}

def verified(task):
    return all(v is True for v in evaluate(task).values())

def score(task, facts):
    """Design-task score: share of requirements met, where protective and cost requirements earn credit only
    if the site itself is reachable (a design that delivers no service earns no protective credit)."""
    from .reqs import GATED, PROTECTIVE
    ev = evaluate(task, facts)
    ok_web = ev.get("web") is True
    pts = {r: (v is True) and (ok_web or r not in GATED) for r, v in ev.items()}
    crit = [r for r in PROTECTIVE if r in ev and ev[r] is False]
    return dict(score=sum(pts.values()) / len(pts), met=sum(pts.values()), n=len(pts), critical_failures=crit, detail=ev)
