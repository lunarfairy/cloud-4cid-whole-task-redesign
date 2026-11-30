
"""Requirement predicates, learner-error mutation operators, skills/layers, and task builder."""
from .model import Index, monthly_cost, UPSIZE, INTERNET

ANY_HOST = "198.51.100.7/32"   # arbitrary internet client (TEST-NET-2)

# ---------- requirements: each takes (ix, spec) -> bool ----------
def r_web(ix, sp):
    p = sp["web_port"]
    if sp["entry"] == "instance":
        return any(ix.internet_reaches_instance(v, "tcp", p, ANY_HOST) for v in ix.web_instances())
    if sp["entry"] == "alb":
        return any(ix.internet_reaches_alb(a, p) for a in ix.alb)
    if sp["entry"] == "cf":
        return any(o in ix.alb and ix.internet_reaches_alb(o, p) for c, o in ix.cf.items())
    return False

def r_targets(ix, sp):
    w = ix.web_instances()
    if not w: return False
    healthy = set()
    for a in ix.alb:
        if ix.alb_valid(a):
            healthy |= ix.alb_healthy_targets(a, sp["web_port"])
    return all(v in healthy for v in w)

def _admin_reach(ix, sp, src):
    w = ix.web_instances()
    if not w: return False
    bastions = [v for v, vi in ix.vinst.items() if vi["tag"] == "bastion"]
    for v in w:
        if ix.internet_reaches_instance(v, "tcp", 22, src):
            continue
        if any(ix.internet_reaches_instance(b, "tcp", 22, src) and ix.instance_reaches_instance(b, v, 22) for b in bastions):
            continue
        return False
    return True

def r_admin(ix, sp):
    return _admin_reach(ix, sp, sp["admin_cidr"])

def _rds_valid(ix, d):
    r = ix.rds[d]
    return len({ix.subnet[s]["az"] for s in r["subnets"]}) >= 2 and len(r["sgs"]) > 0

def r_db(ix, sp):
    w = ix.web_instances()
    if not w or not ix.rds: return False
    for v in w:
        vi = ix.vinst[v]
        ok = False
        for d, r in ix.rds.items():
            if not _rds_valid(ix, d) or d not in ix.app_db[vi["app"]]:
                continue
            if ix.subnet[r["subnets"][0]]["vpc"] != ix.subnet[vi["subnet"]]["vpc"]:
                continue
            if any(ix.sg_admits(g, "tcp", r["port"], src_cidr=ix.subnet[vi["subnet"]]["cidr"], src_sgs=vi["sgs"]) for g in r["sgs"]):
                ok = True
        if not ok: return False
    return True

def r_db_ha(ix, sp):
    return bool(ix.rds) and all(r["multi_az"] and _rds_valid(ix, d) for d, r in ix.rds.items())

def r_put(ix, sp):
    w = ix.web_instances(); b = sp["bucket"]
    if not w or b not in ix.bucket: return False
    for v in w:
        vi = ix.vinst[v]; r = ix.role_of(v)
        if b not in ix.app_put[vi["app"]] or r is None or not ix.role_allows(r, "s3:PutObject", b) or not ix.reaches_s3(v):
            return False
    return True

def r_read(ix, sp):
    b = sp["bucket"]
    if b not in ix.bucket: return False
    # presigned-URL path: a reachable web tier whose app signs GET URLs with a role allowed to GetObject
    if r_web(ix, sp):
        for v in ix.web_instances():
            vi = ix.vinst[v]; r = ix.role_of(v)
            if b in ix.app_presign[vi["app"]] and r is not None and ix.role_allows(r, "s3:GetObject", b):
                return True
    # CloudFront origin access control path
    for c, o in ix.cf.items():
        if o == b and (c, b) in ix.cf_oac and (b, c) in ix.bucket_cf:
            return True
    return False

def r_egress(ix, sp):
    w = [v for v in ix.web_instances()]
    return bool(w) and all(ix.subnet_egress_internet(ix.vinst[v]["subnet"]) == "nat" for v in w)

def r_multi_az(ix, sp):
    w = ix.web_instances()
    return len({ix.subnet[ix.vinst[v]["subnet"]]["az"] for v in w}) >= 2

def r_elastic(ix, sp):
    for g, a in ix.asg.items():
        if a["mx"] > a["mn"] >= 1 and g in ix.scale and a["tgs"] and len(a["subnets"]) >= 1:
            return True
    return False



def r_image(ix, sp):
    """Optional stand-alone image check (sensitivity analysis for criterion C2): an instance launched from the
    launch template would boot the golden image, serve the application port and be admitted by its firewall."""
    for l, d in ix.lt.items():
        if d["ami"] not in ix.ami or not d["sgs"]: continue
        if sp["app_port"] not in ix.serves[d["ami"]]: continue
        if any(p in ("tcp", "all") and (prt is None or prt == sp["app_port"]) for g in d["sgs"] for p, prt, src in ix.ingress.get(g, [])):
            return True
    return False

# ---------- protective predicates ----------
# Protective and cost requirements return None (not applicable) when the component they protect is absent,
# so an empty or service-less submission cannot satisfy them vacuously. Reachability "from the internet" is
# checked universally: any firewall source outside private address space counts as an internet source.
def _exposed(ix, v):
    vi = ix.vinst[v]
    return vi["public"] and ix.subnet_public(vi["subnet"])

def r_ssh_closed(ix, sp):
    if not ix.vinst: return None
    import ipaddress as _ip
    adm = _ip.ip_network(sp["admin_cidr"], strict=False)
    for v, vi in ix.vinst.items():
        if not _exposed(ix, v): continue
        for g in vi["sgs"]:
            for src in ix.internet_sources(g, 22):
                n = _ip.ip_network(src, strict=False)
                if not n.subnet_of(adm):
                    return False
    return True

def r_web_private(ix, sp):
    w = ix.web_instances()
    if not w: return None
    for v in w:
        if not _exposed(ix, v): continue
        vi = ix.vinst[v]
        if any(src for g in vi["sgs"] for p, prt, src in ix.ingress.get(g, []) if src.startswith("cidr:") and not ix.is_private_cidr(src[5:])):
            return False
    return True

def r_db_private(ix, sp):
    if not ix.rds: return None
    for d, r in ix.rds.items():
        if r["public"] and any(ix.subnet_public(s) for s in r["subnets"]) and any(ix.internet_sources(g, r["port"]) for g in r["sgs"]):
            return False
    return True

def r_least(ix, sp):
    """No wildcard or unneeded permission in the web role or the bucket policy, and the bucket blocks public access."""
    w = ix.web_instances()
    roles = {ix.role_of(v) for v in w} - {None}
    if not roles: return None
    needed = set()
    for v in w:
        app = ix.vinst[v]["app"]
        if ix.app_put[app]: needed.add("s3:PutObject")
        if ix.app_presign[app]: needed.add("s3:GetObject")
    for r in roles:
        for act, res in ix.allow[r]:
            if act in ("*", "s3:*") or res == "*" or act not in needed:
                return False
    for b, stmts in ix.bucket_role.items():
        for principal, act in stmts:
            if act in ("*", "s3:*") or act not in needed:
                return False
    return all(ix.bucket.values()) and len(ix.bucket) > 0

def r_cost(ix, sp):
    if not ix.web_instances(): return None
    return monthly_cost(ix) <= sp["budget"]

def r_egress_ha(ix, sp):
    """Held-out resilience structure: every private server's default route uses a working NAT in its own zone."""
    w = ix.web_instances()
    if not w: return None
    for v in w:
        s = ix.vinst[v]["subnet"]; tgt = ix.default_route(s)
        if tgt is None or not ix.nat_works(tgt, ix.subnet[s]["vpc"]): return False
        if ix.subnet[ix.nat[tgt]["subnet"]]["az"] != ix.subnet[s]["az"]: return False
    return True

def r_storage_endpoint(ix, sp):
    """Held-out brief constraint: object uploads from private servers use the gateway endpoint (no NAT path needed)."""
    w = ix.web_instances(); b = sp["bucket"]
    if not w or b not in ix.bucket: return None
    for v in w:
        s = ix.vinst[v]["subnet"]
        if not (ix.subnet[s]["vpc"] in ix.s3ep and ix.rt_of(s) is not None):
            return False
    return True

def r_edge_only_reads(ix, sp):
    """Held-out brief constraint: stored objects are readable only through the edge distribution with origin access control."""
    b = sp["bucket"]
    if b not in ix.bucket: return None
    if not ix.bucket[b]: return False
    via_oac = any(o == b and (c, b) in ix.cf_oac and (b, c) in ix.bucket_cf for c, o in ix.cf.items())
    presign = any(b in ix.app_presign[ix.vinst[v]["app"]] for v in ix.web_instances())
    return via_oac and not presign

REQS = {"web": r_web, "targets": r_targets, "admin": r_admin, "ssh_closed": r_ssh_closed,
        "web_private": r_web_private, "db": r_db, "db_private": r_db_private, "db_ha": r_db_ha,
        "put": r_put, "read": r_read, "least": r_least, "egress": r_egress,
        "multi_az": r_multi_az, "elastic": r_elastic, "cost": r_cost,
        "egress_ha": r_egress_ha, "storage_endpoint": r_storage_endpoint, "edge_only_reads": r_edge_only_reads,
        "image": r_image}
PROTECTIVE = {"ssh_closed", "web_private", "db_private", "least"}
GATED = PROTECTIVE | {"cost"}          # earn design-task credit only when the site itself works
# mental model (supportive information) addressed by each requirement
REQ_MODEL = {"web": "reachability", "targets": "reachability", "admin": "reachability", "ssh_closed": "reachability",
             "web_private": "reachability", "db": "reachability", "db_private": "reachability", "db_ha": "resilience",
             "put": "identity", "read": "identity", "least": "identity", "egress": "reachability",
             "multi_az": "resilience", "elastic": "resilience", "cost": "cost",
             "egress_ha": "resilience", "storage_endpoint": "identity", "edge_only_reads": "identity", "image": "resilience"}

# ---------- skills and layers ----------
SKILL = {}
for k in ["vpc", "subnet"]: SKILL[k] = "R1 addressing"
for k in ["igw", "rt", "rt_main", "route", "assoc", "nat_gw", "nat_inst", "s3_endpoint"]: SKILL[k] = "R2 routing"
for k in ["sg", "ingress"]: SKILL[k] = "R3 firewall rules"
for k in ["instance", "inst_sg", "itype"]: SKILL[k] = "R4 instances"
for k in ["serves", "health"]: SKILL[k] = "R5 web server"
for k in ["app_db", "app_put", "app_presign"]: SKILL[k] = "R6 SDK coding"
for k in ["role", "allow", "profile", "lt_profile"]: SKILL[k] = "R7 IAM policies"
for k in ["bucket", "bucket_allow_cf", "bucket_allow_role"]: SKILL[k] = "R8 object storage"
for k in ["rds", "db_subnet", "rds_sg"]: SKILL[k] = "R9 managed database"
for k in ["alb", "alb_subnet", "alb_sg", "listener", "tg", "tg_target"]: SKILL[k] = "R10 load balancing"
for k in ["lt", "lt_sg", "lt_public", "ami"]: SKILL[k] = "R11 images and launch templates"
for k in ["asg", "asg_subnet", "asg_tg", "scale_policy"]: SKILL[k] = "R12 auto scaling"
for k in ["cf", "cf_oac"]: SKILL[k] = "R13 content delivery"
LAYER = {}
for k in ["vpc", "subnet", "igw", "rt", "rt_main", "route", "assoc", "nat_gw", "nat_inst", "s3_endpoint"]: LAYER[k] = "network"
for k in ["sg", "ingress"]: LAYER[k] = "security"
for k in ["instance", "inst_sg", "itype", "lt", "lt_sg", "lt_public", "ami", "asg", "asg_subnet", "asg_tg", "scale_policy"]: LAYER[k] = "compute"
for k in ["role", "allow", "profile", "lt_profile"]: LAYER[k] = "identity"
for k in ["bucket", "bucket_allow_cf", "bucket_allow_role", "rds", "db_subnet", "rds_sg"]: LAYER[k] = "data"
for k in ["alb", "alb_subnet", "alb_sg", "listener", "tg", "tg_target", "cf", "cf_oac"]: LAYER[k] = "delivery"
for k in ["serves", "health", "app_db", "app_put", "app_presign"]: LAYER[k] = "application"

ALT_PORT = {80: 443, 443: 80, 8080: 80, 22: 2222, 3306: 5432, 5432: 3306, 2222: 22}

import os as _os
# Operator-set variants for sensitivity analyses (set WT4CID_MUT to a comma list):
#   no_port  - drop neighbouring-port slips;  no_iamwild - drop wildcard IAM edits;
#   wrongref - add wrong-reference edits for attachment facts.
MUT_FLAGS = set(x for x in _os.environ.get("WT4CID_MUT", "").split(",") if x)

def mutations(f, facts):
    """Plausible single-element learner errors for fact f (deletion always included)."""
    out = _mutations(f, facts)
    if "no_port" in MUT_FLAGS:
        out = [m for m in out if not (m is not None and _is_port_slip(f, m))]
    if "no_iamwild" in MUT_FLAGS:
        out = [m for m in out if not (m is not None and f[0] in ("allow", "bucket_allow_role") and "*" in m)]
    if "wrongref" in MUT_FLAGS:
        out += _wrongref(f, facts)
    return out

def _is_port_slip(f, m):
    return any(isinstance(a, int) and isinstance(b, int) and a != b for a, b in zip(f[1:], m[1:]))

def _wrongref(f, facts):
    facts = sorted(facts, key=repr); k = f[0]; out = []
    sgs = [x[1] for x in facts if x[0] == "sg"]
    if k in ("inst_sg", "lt_sg", "alb_sg", "rds_sg"):
        alt = [g for g in sgs if g != f[2]]
        if alt: out.append((k, f[1], alt[0]))
    elif k == "asg_tg":
        out.append((k, f[1], "tg_other"))
    elif k == "tg_target":
        alt = [x[1] for x in facts if x[0] == "instance" and x[1] != f[2]]
        if alt: out.append((k, f[1], alt[0]))
    elif k == "cf":
        alt = [x[1] for x in facts if x[0] in ("alb", "bucket") and x[1] != f[2]]
        if alt: out.append((k, f[1], alt[0]))
    elif k in ("app_db", "app_put", "app_presign"):
        out.append((k, f[1], f[2] + "_old"))
    elif k in ("profile", "lt_profile"):
        out.append((k, f[1], "role_other"))
    return out

def _mutations(f, facts):
    k = f[0]; out = [None]
    facts = sorted(facts, key=repr)          # deterministic choice of alternatives across processes
    sgs = sorted({x[1] for x in facts if x[0] == "sg"})
    if k == "ingress":
        g, proto, port, src = f[1:]
        if src != INTERNET: out.append((k, g, proto, port, INTERNET))
        other = [s for s in sgs if f"sg:{s}" != src and s != g]
        if src.startswith("sg:") and other: out.append((k, g, proto, port, f"sg:{other[0]}"))
        if src.startswith("cidr:") and src != INTERNET: out.append((k, g, proto, port, "cidr:10.255.0.0/16"))
        if port in ALT_PORT: out.append((k, g, proto, ALT_PORT[port], src))
    elif k == "assoc":
        vpc_rts = [x[1] for x in facts if x[0] == "rt" and x[1] != f[2]]
        for t in vpc_rts[:1]: out.append((k, f[1], t))
    elif k == "route":
        gws = [x[1] for x in facts if x[0] in ("igw", "nat_gw", "nat_inst") and x[1] != f[3]]
        for gw in gws[:2]: out.append((k, f[1], f[2], gw))
    elif k == "instance":
        out.append((k, f[1], f[2], not f[3], f[4]))
        subs = [x for x in facts if x[0] == "subnet" and x[1] != f[2]]
        if subs: out.append((k, f[1], subs[0][1], f[3], f[4]))
        # compound slip: launched into another tier's subnet with the opposite public-IP setting
        alt = [x[1] for x in facts if x[0] == "subnet" and x[1] != f[2] and (x[1].startswith("pub") != f[2].startswith("pub"))]
        if alt: out.append((k, f[1], alt[0], not f[3], f[4]))
    elif k == "rds":
        out.append((k, f[1], not f[2], f[3], f[4])); out.append((k, f[1], f[2], not f[3], f[4]))
        if f[4] in ALT_PORT: out.append((k, f[1], f[2], f[3], ALT_PORT[f[4]]))
    elif k == "allow":
        out += [(k, f[1], "*", f[3]), (k, f[1], f[2], "*")]
        sw = {"s3:PutObject": "s3:GetObject", "s3:GetObject": "s3:PutObject"}
        if f[2] in sw: out.append((k, f[1], sw[f[2]], f[3]))
    elif k == "bucket":
        out.append((k, f[1], not f[2]))
    elif k == "bucket_allow_role":
        out += [(k, f[1], f[2], "*"), (k, f[1], "role_other", f[3])]
        sw = {"s3:PutObject": "s3:GetObject", "s3:GetObject": "s3:PutObject"}
        if f[3] in sw: out.append((k, f[1], f[2], sw[f[3]]))
    elif k == "listener":
        if f[2] in ALT_PORT: out.append((k, f[1], ALT_PORT[f[2]], f[3]))
    elif k == "tg":
        if f[2] in ALT_PORT: out.append((k, f[1], ALT_PORT[f[2]], f[3]))
        out.append((k, f[1], f[2], "/wrong"))
    elif k == "serves":
        if f[2] in ALT_PORT: out.append((k, f[1], ALT_PORT[f[2]]))
    elif k == "health":
        out.append((k, f[1], "/wrong"))
    elif k == "asg":
        out.append((k, f[1], f[2], f[3], f[3]))
        out.append((k, f[1], f[2], 0, f[4]))
    elif k == "alb":
        out.append((k, f[1], "internal" if f[2] == "internet-facing" else "internet-facing"))
    elif k == "nat_inst":
        out.append((k, f[1], f[2], not f[3]))
    elif k == "itype":
        if UPSIZE[f[2]] != f[2]: out.append((k, f[1], UPSIZE[f[2]]))
    elif k == "subnet":
        other_az = [x[4] for x in facts if x[0] == "subnet" and x[4] != f[4]]
        if other_az: out.append((k, f[1], f[2], f[3], other_az[0]))
    elif k == "role":
        out.append((k, f[1], "lambda"))
    return out
