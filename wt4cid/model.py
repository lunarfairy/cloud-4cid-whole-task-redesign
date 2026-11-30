
"""Executable architecture model for whole-task analysis (wt4cid).

A configuration is a set of facts (tuples). Facts are either *given* (provided by the
environment, e.g. a default VPC) or *learner elements* (decisions the learner must make).
Requirement predicates evaluate a configuration. Simplifications (documented in the paper):
security-group egress is allow-all (AWS default); network ACLs are default-allow; DNS,
TLS certificate validity and service quotas are not modelled; reachability is evaluated for
TCP to a named port, plus ICMP echo for the 'ping' probe.
"""
from collections import defaultdict
import ipaddress

INTERNET = "cidr:0.0.0.0/0"

class Index:
    """Pre-indexed view of a configuration for fast predicate evaluation."""
    def __init__(self, facts):
        self.facts = facts
        by = defaultdict(list)
        for f in facts:
            by[f[0]].append(f)
        self.by = by
        self.vpc = {f[1]: f[2] for f in by["vpc"]}
        self.subnet = {f[1]: dict(vpc=f[2], cidr=f[3], az=f[4]) for f in by["subnet"] if f[2] in self.vpc}
        self.igw = {f[1]: f[2] for f in by["igw"] if f[2] in self.vpc}
        self.rt = {f[1]: f[2] for f in by["rt"] if f[2] in self.vpc}
        # Explicit main route table; a subnet without an explicit association uses its VPC's main table.
        # A VPC without an rt_main fact has an implicit main table holding only the local route.
        self.rt_main = {f[1]: f[2] for f in by["rt_main"] if f[1] in self.vpc and f[2] in self.rt}
        self.routes = defaultdict(list)
        for f in by["route"]:
            if f[1] in self.rt:
                self.routes[f[1]].append((f[2], f[3]))
        self.assoc = {}
        for f in by["assoc"]:
            if f[1] in self.subnet and f[2] in self.rt and self.rt[f[2]] == self.subnet[f[1]]["vpc"]:
                self.assoc[f[1]] = f[2]
        self.nat = {}
        for f in by["nat_gw"]:
            if f[2] in self.subnet:
                self.nat[f[1]] = dict(subnet=f[2], kind="gw", ok=True)
        self.sg = {f[1]: f[2] for f in by["sg"] if f[2] in self.vpc}
        self.ingress = defaultdict(list)
        for f in by["ingress"]:
            if f[1] in self.sg:
                self.ingress[f[1]].append((f[2], f[3], f[4]))
        # NAT instances behave as instances with a forwarding role
        for f in by["nat_inst"]:
            if f[2] in self.subnet:
                self.nat[f[1]] = dict(subnet=f[2], kind="inst", ok=bool(f[3]))
        self.itype = {f[1]: f[2] for f in by["itype"]}
        # --- instances (static) ---
        self.inst = {}
        for f in by["instance"]:
            if f[2] in self.subnet:
                self.inst[f[1]] = dict(subnet=f[2], public=bool(f[3]), tag=f[4], sgs=set(), app=f[1], profile=None)
        for f in by["inst_sg"]:
            if f[1] in self.inst and f[2] in self.sg:
                self.inst[f[1]]["sgs"].add(f[2])
        for f in by["profile"]:
            if f[1] in self.inst:
                self.inst[f[1]]["profile"] = f[2]
        # --- launch templates / ASG produce virtual instances ---
        self.lt = {f[1]: dict(ami=f[2], sgs=set(), profile=None) for f in by["lt"]}
        for f in by["lt_sg"]:
            if f[1] in self.lt and f[2] in self.sg:
                self.lt[f[1]]["sgs"].add(f[2])
        for f in by["lt_profile"]:
            if f[1] in self.lt:
                self.lt[f[1]]["profile"] = f[2]
        self.ami = {f[1] for f in by["ami"]}
        self.lt_public = {f[1] for f in by["lt_public"]}
        self.asg = {}
        for f in by["asg"]:
            if f[2] in self.lt and self.lt[f[2]]["ami"] in self.ami:
                self.asg[f[1]] = dict(lt=f[2], mn=f[3], mx=f[4], subnets=[], tgs=set())
        for f in by["asg_subnet"]:
            if f[1] in self.asg and f[2] in self.subnet:
                self.asg[f[1]]["subnets"].append(f[2])
        for f in by["asg_tg"]:
            if f[1] in self.asg:
                self.asg[f[1]]["tgs"].add(f[2])
        self.vinst = dict(self.inst)
        for g, a in self.asg.items():
            # The group runs at its minimum (desired) capacity, spread round-robin over its subnets
            if a["mn"] < 1 or not a["subnets"]:
                continue
            lt = self.lt[a["lt"]]
            subs = sorted(a["subnets"], key=lambda x: (self.subnet[x]["az"], x))
            for i in range(a["mn"]):
                s = subs[i % len(subs)]
                self.vinst[f"{g}#{i}@{s}"] = dict(subnet=s, public=(a["lt"] in self.lt_public), tag="web", sgs=set(lt["sgs"]),
                                                  app=lt["ami"], profile=lt["profile"], asg=g)
        # app facts keyed by app owner (instance name or AMI name)
        self.serves = defaultdict(set)
        for f in by["serves"]:
            self.serves[f[1]].add(f[2])
        self.health = defaultdict(set)
        for f in by["health"]:
            self.health[f[1]].add(f[2])
        self.app_db = defaultdict(set); [self.app_db[f[1]].add(f[2]) for f in by["app_db"]]
        self.app_put = defaultdict(set); [self.app_put[f[1]].add(f[2]) for f in by["app_put"]]
        self.app_presign = defaultdict(set); [self.app_presign[f[1]].add(f[2]) for f in by["app_presign"]]
        # --- IAM ---
        self.role = {f[1]: f[2] for f in by["role"]}
        self.allow = defaultdict(list)
        for f in by["allow"]:
            if f[1] in self.role:
                self.allow[f[1]].append((f[2], f[3]))
        self.bucket = {f[1]: bool(f[2]) for f in by["bucket"]}
        self.bucket_cf = {(f[1], f[2]) for f in by["bucket_allow_cf"]}
        # Resource-based bucket policy statements granting a role an action (held-out identity structure)
        self.bucket_role = defaultdict(list)
        for f in by["bucket_allow_role"]:
            if f[1] in self.bucket:
                self.bucket_role[f[1]].append((f[2], f[3]))
        self.s3ep = {f[1] for f in by["s3_endpoint"]}  # (vpc) gateway endpoint on all RTs of vpc
        # --- RDS ---
        self.rds = {f[1]: dict(public=bool(f[2]), multi_az=bool(f[3]), port=f[4], subnets=[], sgs=set()) for f in by["rds"]}
        for f in by["db_subnet"]:
            if f[1] in self.rds and f[2] in self.subnet:
                self.rds[f[1]]["subnets"].append(f[2])
        for f in by["rds_sg"]:
            if f[1] in self.rds and f[2] in self.sg:
                self.rds[f[1]]["sgs"].add(f[2])
        # --- ALB ---
        self.alb = {f[1]: dict(scheme=f[2], subnets=[], sgs=set(), listeners=[]) for f in by["alb"]}
        for f in by["alb_subnet"]:
            if f[1] in self.alb and f[2] in self.subnet:
                self.alb[f[1]]["subnets"].append(f[2])
        for f in by["alb_sg"]:
            if f[1] in self.alb and f[2] in self.sg:
                self.alb[f[1]]["sgs"].add(f[2])
        self.tg = {f[1]: dict(port=f[2], hc=f[3], targets=set()) for f in by["tg"]}
        for f in by["listener"]:
            if f[1] in self.alb and f[3] in self.tg:
                self.alb[f[1]]["listeners"].append((f[2], f[3]))
        for f in by["tg_target"]:
            if f[1] in self.tg and f[2] in self.inst:
                self.tg[f[1]]["targets"].add(f[2])
        for g, a in self.asg.items():
            for t in a["tgs"]:
                if t in self.tg:
                    for v, vi in self.vinst.items():
                        if vi.get("asg") == g:
                            self.tg[t]["targets"].add(v)
        self.scale = {f[1] for f in by["scale_policy"]}
        self.cf = {f[1]: f[2] for f in by["cf"]}
        self.cf_oac = {(f[1], f[2]) for f in by["cf_oac"]}

    # ---------------- network helpers ----------------
    def rt_of(self, s):
        if s in self.assoc:
            return self.assoc[s]
        return self.rt_main.get(self.subnet[s]["vpc"]) if s in self.subnet else None

    def default_route(self, s):
        t = self.rt_of(s)
        if t is None:
            return None
        for dest, tgt in self.routes[t]:
            if dest == "0.0.0.0/0":
                return tgt
        return None

    def subnet_public(self, s):
        """Subnet routes 0.0.0.0/0 to an attached IGW of its VPC."""
        tgt = self.default_route(s)
        return tgt in self.igw and self.igw[tgt] == self.subnet[s]["vpc"]

    def nat_works(self, n, vpc):
        if n not in self.nat:
            return False
        nd = self.nat[n]
        s = nd["subnet"]
        if self.subnet[s]["vpc"] != vpc or not nd["ok"]:
            return False
        if not self.subnet_public(s):
            return False
        if nd["kind"] == "inst":
            # NAT instance needs an SG admitting traffic from the VPC
            sgs = [f[2] for f in self.by["inst_sg"] if f[1] == n]
            vc = self.vpc[vpc]
            ok = any(self.sg_admits_cidr(g, "all", None, vc) for g in sgs)
            if not ok:
                return False
        return True

    def subnet_egress_internet(self, s):
        if self.subnet_public(s):
            return "igw"
        tgt = self.default_route(s)
        if tgt is not None and self.nat_works(tgt, self.subnet[s]["vpc"]):
            return "nat"
        return None

    def sg_admits(self, g, proto, port, src_cidr=None, src_sgs=()):
        for p, prt, src in self.ingress.get(g, []):
            if p not in (proto, "all"):
                continue
            if p != "all" and prt is not None and port is not None and prt != port:
                continue
            if src.startswith("sg:") and src[3:] in src_sgs:
                return True
            if src.startswith("cidr:") and src_cidr is not None:
                try:
                    if ipaddress.ip_network(src_cidr, strict=False).subnet_of(ipaddress.ip_network(src[5:], strict=False)):
                        return True
                except ValueError:
                    pass
        return False

    @staticmethod
    def is_private_cidr(c):
        try:
            n = ipaddress.ip_network(c, strict=False)
        except ValueError:
            return False
        return any(n.subnet_of(ipaddress.ip_network(p)) for p in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))

    def internet_sources(self, g, port):
        """CIDR sources outside private address space that group g admits on port (any protocol rule covering it)."""
        out = []
        for p, prt, src in self.ingress.get(g, []):
            if not src.startswith("cidr:"):
                continue
            if p != "all" and prt is not None and prt != port:
                continue
            if not self.is_private_cidr(src[5:]):
                out.append(src[5:])
        return out

    def sg_admits_cidr(self, g, proto, port, cidr):
        return self.sg_admits(g, proto, port, src_cidr=cidr)

    def internet_reaches_instance(self, v, proto="tcp", port=80, src_cidr="0.0.0.0/0"):
        vi = self.vinst.get(v)
        if vi is None or not vi["public"]:
            return False
        if not self.subnet_public(vi["subnet"]):
            return False
        if not any(self.sg_admits(g, proto, port, src_cidr=src_cidr) for g in vi["sgs"]):
            return False
        if proto == "icmp":
            return True
        return port == 22 or port in self.serves[vi["app"]]

    def instance_reaches_instance(self, a, b, port):
        A, B = self.vinst.get(a), self.vinst.get(b)
        if A is None or B is None:
            return False
        if self.subnet[A["subnet"]]["vpc"] != self.subnet[B["subnet"]]["vpc"]:
            return False
        ok = any(self.sg_admits(g, "tcp", port, src_cidr=self.subnet[A["subnet"]]["cidr"], src_sgs=A["sgs"]) for g in B["sgs"])
        if not ok:
            return False
        return port == 22 or port in self.serves[B["app"]]

    def alb_valid(self, a):
        al = self.alb.get(a)
        if al is None:
            return False
        azs = {self.subnet[s]["az"] for s in al["subnets"]}
        return len(azs) >= 2 and len(al["sgs"]) > 0

    def alb_target_healthy(self, a, tg, v):
        al, T, vi = self.alb[a], self.tg[tg], self.vinst.get(v)
        if vi is None:
            return False
        if self.subnet[vi["subnet"]]["vpc"] != self.subnet[al["subnets"][0]]["vpc"]:
            return False
        alb_cidrs = [self.subnet[s]["cidr"] for s in al["subnets"]]
        adm = any(self.sg_admits(g, "tcp", T["port"], src_cidr=c, src_sgs=al["sgs"]) for g in vi["sgs"] for c in alb_cidrs)
        if not adm:
            return False
        return T["port"] in self.serves[vi["app"]] and T["hc"] in self.health[vi["app"]]

    def alb_healthy_targets(self, a, port):
        al = self.alb[a]
        out = set()
        for lp, tg in al["listeners"]:
            if lp != port:
                continue
            for v in self.tg[tg]["targets"]:
                if self.alb_target_healthy(a, tg, v):
                    out.add(v)
        return out

    def internet_reaches_alb(self, a, port):
        if not self.alb_valid(a):
            return False
        al = self.alb[a]
        if al["scheme"] != "internet-facing":
            return False
        if not all(self.subnet_public(s) for s in al["subnets"]):
            return False
        if not any(self.sg_admits(g, "tcp", port, src_cidr="0.0.0.0/0") for g in al["sgs"]):
            return False
        return len(self.alb_healthy_targets(a, port)) > 0

    # ---------------- IAM / S3 ----------------
    def role_of(self, v):
        vi = self.vinst.get(v)
        if vi is None:
            return None
        r = vi["profile"]
        if r in self.role and self.role[r] == "ec2":
            return r
        return None

    def role_allows(self, r, action, bucket):
        """Same-account access: an identity policy on the role OR a bucket policy naming the role suffices."""
        for act, res in self.allow.get(r, []):
            if act in (action, "s3:*", "*") and res in (f"{bucket}/*", "*", f"arn:{bucket}/*"):
                return True
        for principal, act in self.bucket_role.get(bucket, []):
            if principal == r and act in (action, "s3:*", "*"):
                return True
        return False

    def reaches_s3(self, v):
        vi = self.vinst[v]
        s = vi["subnet"]
        if self.subnet[s]["vpc"] in self.s3ep and self.rt_of(s) is not None:
            return True
        e = self.subnet_egress_internet(s)
        if e == "igw":
            return vi["public"]
        return e == "nat"

    def web_instances(self):
        return [v for v, vi in self.vinst.items() if vi["tag"] == "web"]


# ---------------- cost model (stylised, illustrative monthly USD) ----------------
PRICE = {"t3.micro": 8, "t3.small": 16, "t3.medium": 31, "t3.large": 61,
         "nat_gw": 33, "nat_inst": 8, "alb": 18, "rds_single": 15, "rds_multi": 30, "cf": 5, "bucket": 1}
UPSIZE = {"t3.micro": "t3.small", "t3.small": "t3.medium", "t3.medium": "t3.large", "t3.large": "t3.large"}

def monthly_cost(ix):
    c = 0
    for i, d in ix.inst.items():
        c += PRICE.get(ix.itype.get(i, "t3.micro"), 8)
    for g, a in ix.asg.items():
        c += PRICE.get(ix.itype.get(a["lt"], "t3.micro"), 8) * max(a["mn"], 0)
    c += PRICE["nat_gw"] * sum(1 for n in ix.nat.values() if n["kind"] == "gw")
    c += PRICE["nat_inst"] * sum(1 for n in ix.nat.values() if n["kind"] == "inst")   # NAT instances are priced
    c += PRICE["alb"] * len(ix.alb)
    for d in ix.rds.values():
        c += PRICE["rds_multi"] if d["multi_az"] else PRICE["rds_single"]
    c += PRICE["cf"] * len(ix.cf) + PRICE["bucket"] * len(ix.bucket)
    return c
