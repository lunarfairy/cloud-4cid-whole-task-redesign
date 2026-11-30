
"""Regenerate Fig1-Fig6 from results/ (run from package root: python scripts/figures2.py OUTDIR).
All lettering is Arial/Helvetica at 8 pt (panel letters 9 pt) at the printed width of 4.75 in."""
import os, sys, json, glob
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib as mpl, matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Wedge, Rectangle
from matplotlib.ticker import MaxNLocator
from wt4cid.reqs import REQ_MODEL, PROTECTIVE
FS = 8
mpl.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"], "font.size": FS,
                     "axes.labelsize": FS, "axes.titlesize": FS, "xtick.labelsize": FS, "ytick.labelsize": FS, "legend.fontsize": FS,
                     "axes.linewidth": 0.6, "axes.spines.right": False, "axes.spines.top": False, "legend.frameon": False,
                     "lines.linewidth": 1.2, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 3, "ytick.major.size": 3,
                     "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 600, "figure.dpi": 150})
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results", "figs"); os.makedirs(OUT, exist_ok=True)
R = os.path.join(ROOT, "results"); NU = json.load(open(os.path.join(R, "numbers_v2.json")))
W = 4.75
def panel_letter(ax, letter, dx=-0.16, dy=1.03):
    ax.text(dx, dy, letter, transform=ax.transAxes, fontweight="bold", fontsize=9, va="bottom", ha="left")
def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    fig.savefig(os.path.join(OUT, name + ".tif"), dpi=600, bbox_inches="tight", pad_inches=0.02, pil_kwargs={"compression": "tiff_lzw"})
    plt.close(fig)
C_TASK, C_SI, C_PI, C_PT = "#2c6e9b", "#e9c46a", "#7a7a7a", "#8a5a9e"
C_BP, C_OR, C_GREY = "#2c6e9b", "#c26d2e", "#9aa9b5"
# ---------------- Fig 1: blueprint ----------------
TC_SHORT = ["One public server in\na provided network", "Load-balanced servers,\nuploads via a role", "Own network with a\nprivate database",
            "Golden image, auto\nscaling in two zones", "Private tier, edge\ndelivery, signed reads", "Redesign for\nresilience and cost"]
SI = ["Reachability model;\nsystematic approach", "Identity model:\nrole, policy, action", "Tier isolation,\nroutes, SG references",
      "Elasticity model:\nhealth, capacity", "Defence in depth;\negress; edge caching", "Availability-cost\ntrade-offs"]
fig, ax = plt.subplots(figsize=(W, 4.7)); ax.set_xlim(0, 100); ax.set_ylim(0, 110); ax.axis("off")
for k in range(6):
    row, col = divmod(k, 3); x0 = 1 + col * 33.2; y0 = 50 - row * 41
    ax.add_patch(FancyBboxPatch((x0, y0 + 11), 31, 26, boxstyle="round,pad=0.3,rounding_size=1.2", fc="#eef4f8", ec=C_TASK, lw=0.8))
    ax.text(x0 + 1.2, y0 + 35.6, f"TC{k+1}", fontsize=FS, fontweight="bold", color=C_TASK, va="top")
    ax.text(x0 + 15.5, y0 + 31.2, TC_SHORT[k], fontsize=FS, ha="center", va="top", linespacing=1.1)
    for j, f in enumerate([1.0, 0.66, 0.33, 0.0]):
        cx, cy = x0 + 5.0 + j * 7.0, y0 + 15.2
        ax.add_patch(Circle((cx, cy), 2.4, fc="white", ec=C_TASK, lw=0.8))
        if f > 0: ax.add_patch(Wedge((cx, cy), 2.4, 90 - 360 * f, 90, fc=C_TASK, ec="none"))
        ax.annotate("", xy=(cx, cy + 2.6), xytext=(cx, cy + 5.4), arrowprops=dict(arrowstyle="-|>", lw=0.5, color=C_PI, mutation_scale=5))
    ax.add_patch(Rectangle((x0 - 0.3, y0 + 0.5), 31.6, 9.0, fc=C_SI, ec="none", alpha=0.55))
    ax.text(x0 + 15.5, y0 + 5.0, SI[k], fontsize=FS, ha="center", va="center", linespacing=1.05)
ax.text(1, 108.0, "Support fades over the learning tasks:", fontsize=FS, color=C_TASK, va="center")
for cx, (f, l) in zip([4, 37, 63], [(1.0, "modelling example"), (0.5, "completion"), (0.0, "conventional")]):
    ax.add_patch(Circle((cx, 103.0), 1.5, fc="white", ec=C_TASK, lw=0.7))
    if f > 0: ax.add_patch(Wedge((cx, 103.0), 1.5, 90 - 360 * f, 90, fc=C_TASK, ec="none"))
    ax.text(cx + 2.6, 103.0, l, fontsize=FS, va="center")
ax.add_patch(Rectangle((1, 96.7), 5, 2.6, fc=C_SI, ec="none", alpha=0.55)); ax.text(7.5, 98.0, "supportive information", fontsize=FS, va="center")
ax.annotate("", xy=(54, 96.7), xytext=(54, 99.5), arrowprops=dict(arrowstyle="-|>", lw=0.5, color=C_PI, mutation_scale=5))
ax.text(56, 98.0, "procedural information", fontsize=FS, va="center")
ax.text(1, 3.0, "Part-task practice:", fontsize=FS, va="center", color=C_PT)
for xx, lab_ in zip([28, 55, 80], ["R1 addresses", "R3 firewall", "R7 policies"]):
    for q in range(3): ax.add_patch(Circle((xx + q * 1.6, 3.0), 0.6, fc=C_PT, ec="none"))
    ax.text(xx + 4.6, 3.0, lab_, fontsize=FS, va="center")
save(fig, "Fig1")
# ---------------- Fig 2: skill hierarchy (vertical) ----------------
H = json.load(open(os.path.join(ROOT, "data", "skill_hierarchy.json"))); cent = NU["skill_centrality"]
nr, rec = H["nonrecurrent"], H["recurrent"]
short_r = {"R1": "Address planning", "R2": "Routing and NAT", "R3": "Firewall rules", "R4": "Instances", "R5": "Web server", "R6": "SDK calls",
           "R7": "Identity policies", "R8": "Object storage", "R9": "Managed database", "R10": "Load balancing", "R11": "Images, templates",
           "R12": "Auto scaling", "R13": "Content delivery", "R14": "Infrastructure code", "R15": "Layer probing", "R16": "Cost estimation"}
short_n = {"N1": "Analyse requirements", "N2": "Design reachability", "N3": "Design identity", "N4": "Design resilience",
           "N5": "Implement reproducibly", "N6": "Verify, troubleshoot", "N7": "Price and justify"}
def cval(rid):
    for k, v in cent.items():
        if k.split()[0] == rid: return v
    return None
fig, ax = plt.subplots(figsize=(W, 4.4)); ax.set_xlim(0, 104); ax.set_ylim(-1.5, 17.2); ax.axis("off")
yr = {r["id"]: 15.6 - i for i, r in enumerate(rec)}
yn = {n["id"]: 15.6 - i * (15.0 / 6) for i, n in enumerate(nr)}
for n in nr:
    for e in n["enabled_by"]:
        ax.plot([38.4, 44.2], [yn[n["id"]], yr[e]], color="#b8c4cc", lw=0.45, zorder=0)
for n in nr:
    ax.add_patch(FancyBboxPatch((0.3, yn[n["id"]] - 0.42), 37.8, 0.84, boxstyle="round,pad=0.12,rounding_size=0.3", fc="#eef4f8", ec=C_TASK, lw=0.7))
    ax.text(1.2, yn[n["id"]], f"{n['id']} {short_n[n['id']]}", fontsize=FS, va="center")
for r in rec:
    pt = r.get("part_task_selected", r["id"] in ("R1", "R3", "R7"))
    ax.add_patch(FancyBboxPatch((44.4, yr[r["id"]] - 0.4), 34, 0.8, boxstyle="round,pad=0.1,rounding_size=0.3",
                                fc=("#e7dcee" if pt else "white"), ec=(C_PT if pt else "#7a7a7a"), lw=0.6))
    ax.text(45.2, yr[r["id"]], f"{r['id']} {short_r[r['id']]}", fontsize=FS, va="center")
    v = cval(r["id"])
    if v is not None:
        ax.add_patch(Rectangle((80.5, yr[r["id"]] - 0.28), 15 * v / 0.6, 0.56, fc=C_TASK, ec="none"))
        ax.text(81.1 + 15 * v / 0.6, yr[r["id"]], f"{100*v:.0f}%", fontsize=FS, va="center")
    else:
        ax.text(80.5, yr[r["id"]], "task level", fontsize=FS, va="center", color="#555555")
ax.text(0.5, 16.75, "Non-recurrent skills", fontsize=FS, fontweight="bold", va="center")
ax.text(44.4, 16.75, "Recurrent skills", fontsize=FS, fontweight="bold", va="center")
ax.text(80.5, 16.75, "Share of pairs", fontsize=FS, fontweight="bold", va="center")
ax.add_patch(Rectangle((0.5, -1.15), 3, 0.6, fc="#e7dcee", ec=C_PT, lw=0.6)); ax.text(4.5, -0.85, "part-task practice", fontsize=FS, va="center")
save(fig, "Fig2")
# ---------------- Fig 3: profiles ----------------
st = pd.read_csv(os.path.join(R, "stage_table_v2.csv"))
ylab = {"raw": "Raw interactivity\n(elements)", "A1": "Predicted load, A1\n(chunks)", "A2": "Predicted load, A2\n(chunks)"}
tU = NU["U_ei_by_req"]; order = sorted(tU, key=lambda r: tU[r])
mcol = {"reachability": "#2c6e9b", "identity": "#8a5a9e", "resilience": "#3a8f5c", "cost": "#7a7a7a"}
rname = {"web": "site reachable", "targets": "targets healthy", "admin": "admin access", "ssh_closed": "SSH closed", "web_private": "servers private",
         "egress": "private egress", "db": "app-database link", "db_private": "database private", "put": "upload via role", "read": "signed retrieval",
         "least": "least privilege", "multi_az": "two zones", "elastic": "scales with load", "cost": "within budget"}
fig, axs = plt.subplots(2, 2, figsize=(W, 4.3))
for ax_, col, let in zip([axs[0, 0], axs[0, 1], axs[1, 0]], ["raw", "A1", "A2"], "abc"):
    for seq, c, mk, lab_ in [("original", C_OR, "s", "Original stages"), ("blueprint", C_BP, "o", "Task classes")]:
        d = st[st.seq == seq]; x = np.arange(1, len(d) + 1)
        ax_.plot(x[:-1], d[col].iloc[:-1], color=c, marker=mk, ms=3.5, lw=1.1, label=lab_)
        ax_.plot(x[-2:], d[col].iloc[-2:], color=c, lw=0.8, ls=":")
        ax_.plot(x[-1], d[col].iloc[-1], marker=mk, ms=3.8, mfc="white", mec=c, ls="none")
    ax_.set_ylabel(ylab[col]); ax_.set_xticks(range(1, 7)); ax_.set_xlabel("Stage or class")
    ax_.set_ylim(0, 34); ax_.margins(x=0.06); panel_letter(ax_, let, dx=-0.3)
axs[0, 0].legend(loc="lower right", handlelength=1.5)
ax = axs[1, 1]; y = np.arange(len(order))
for yi, r in zip(y, order):
    ax.barh(yi, tU[r], color=mcol[REQ_MODEL[r]], height=0.7, hatch=("/////" if r in PROTECTIVE else None), edgecolor="white", lw=0)
    if tU[r] == 0: ax.plot(0.4, yi, marker="o", ms=3, mfc="white", mec=mcol[REQ_MODEL[r]], mew=0.8, clip_on=False)
ax.set_yticks(y); ax.set_yticklabels([rname[r] for r in order]); ax.set_xlabel("Interactivity set size")
ax.set_xlim(0, 34); panel_letter(ax, "d", dx=-0.62)
for k_, (m, c) in enumerate(mcol.items()): ax.text(33, 5.0 - k_ * 1.4, m, color=c, fontsize=FS, ha="right", va="center")
fig.tight_layout(w_pad=0.6, h_pad=0.8); save(fig, "Fig3")
# ---------------- Fig 4: sequence space ----------------
dfs = pd.concat([pd.read_csv(f, usecols=["K", "chain", "A1_full_peak", "A2_full_peak"]) for f in sorted(glob.glob(os.path.join(R, "seq2", "canon_s*.csv")) + glob.glob(os.path.join(R, "seq2", "canon_s*.csv.gz")))])
g3 = dfs[dfs.K == 3]; ORIG = "base|ami+data+net|cdn+elastic+lb+objid+objread+private"; o = g3[g3.chain == ORIG].iloc[0]
cnt = g3.groupby(["A1_full_peak", "A2_full_peak"]).size().reset_index(name="n")
fig, axs = plt.subplots(1, 2, figsize=(W, 2.55))
ax = axs[0]
ax.scatter(cnt.A1_full_peak, cnt.A2_full_peak, s=3 + cnt.n * 0.6, c=C_GREY, alpha=0.8, edgecolors="none")
ax.scatter([o.A1_full_peak], [o.A2_full_peak], marker="s", s=30, facecolor=C_OR, edgecolor="black", lw=0.4, zorder=4)
ax.annotate("original", xy=(o.A1_full_peak, o.A2_full_peak), xytext=(o.A1_full_peak + 1.5, o.A2_full_peak + 2.5), fontsize=FS, color=C_OR,
            arrowprops=dict(arrowstyle="-", lw=0.5, color=C_OR))
ax.set_xlabel("Peak load, A1"); ax.set_ylabel("Peak load, A2"); ax.margins(0.08); panel_letter(ax, "a", dx=-0.22)
ax.xaxis.set_major_locator(MaxNLocator(integer=True)); ax.yaxis.set_major_locator(MaxNLocator(integer=True))
ax = axs[1]
pf = pd.DataFrame(NU["pareto_admissible"]); bl = pd.DataFrame(NU["baselines"])
for _, r in pf.iterrows():
    ax.scatter(r.P1, r.P2, s=46, marker="o", facecolor="white", edgecolor=C_BP, lw=1.0, zorder=3)
    ax.text(r.P1, r.P2, str(int(r.K)), fontsize=7, ha="center", va="center", color=C_BP, zorder=4)
lab_bl = {"Original stage ladder": "original", "Original with Stage 3 split (four stages)": "split S3",
          "Balanced novelty (five stages)": "balanced novelty"}
for _, r in bl.iterrows():
    if r.baseline == "Blueprint":
        ax.scatter(r.P1, r.P2, marker="*", s=95, color=C_BP, zorder=5); ax.annotate("blueprint (5 stages)", xy=(r.P1, r.P2), xytext=(r.P1 + 1.4, r.P2 - 1.4), fontsize=FS, color=C_BP,
                                                                                  arrowprops=dict(arrowstyle="-", lw=0.5, color=C_BP))
    elif r.baseline in lab_bl:
        ax.scatter(r.P1, r.P2, marker="s", s=22, color=(C_OR if r.baseline.startswith("Original stage") else "#7a7a7a"), zorder=3)
        ax.annotate(lab_bl[r.baseline], xy=(r.P1, r.P2), xytext=(r.P1 + 0.8, r.P2 + 1.2), fontsize=FS, color=(C_OR if r.baseline.startswith("Original stage") else "#555555"))
ax.set_xlabel("Peak load, A1"); ax.set_ylabel("Peak load, A2"); ax.set_xlim(10.5, 24); ax.set_ylim(10, 28)
ax.text(10.8, 26.6, "front: number of stages", fontsize=FS, color=C_BP)
panel_letter(ax, "b", dx=-0.22)
fig.tight_layout(w_pad=1.2); save(fig, "Fig4")
# ---------------- Fig 5: pools and bank ----------------
ps = pd.read_csv(os.path.join(R, "pool_summary_v2.csv")); bt = NU["pool"]["between_adjacent"]; x = np.arange(1, len(ps) + 1)
bank = pd.read_csv(os.path.join(R, "items_v2.csv"))
fig, axs = plt.subplots(2, 2, figsize=(W, 4.0))
ax = axs[0, 0]; ax.plot(x, ps.within_jaccard, marker="o", ms=3.5, color=C_BP); ax.plot(np.arange(1.5, len(ps) + 0.5, 1), bt, marker="D", ms=3, color="#7a7a7a", ls="--", lw=0.9)
ax.text(2.6, 0.72, "between classes", fontsize=FS, color="#555555"); ax.text(1.0, 0.08, "within class", fontsize=FS, color=C_BP)
ax.set_xticks(x); ax.set_xticklabels([f"{i}" for i in x]); ax.set_xlabel("Task class"); ax.set_ylabel("Structural distance"); ax.set_ylim(0, 0.9); panel_letter(ax, "a", dx=-0.3)
ax = axs[0, 1]; ax.bar(x, ps.n_struct, color=C_BP, width=0.6, alpha=0.85); ax2 = ax.twinx()
ax2.plot(x, ps.n_decision, color=C_OR, marker="o", ms=3.5, lw=1.0); ax2.set_ylim(0, 5); ax2.set_ylabel("Decision signatures", color=C_OR); ax2.spines["right"].set_visible(True)
ax.set_xticks(x); ax.set_xlabel("Task class"); ax.set_ylabel("Structural variants", color=C_BP); ax.set_ylim(0, 200); panel_letter(ax, "b", dx=-0.3)
ax = axs[1, 0]; w_ = 0.36
ax.bar(x - w_ / 2, ps.n_L1, width=w_, color="#9ecae1", label="L1 blanks"); ax.bar(x + w_ / 2, ps.n_L2, width=w_, color=C_BP, label="L2 blanks")
ax.plot(x, ps.loc_cand, color=C_OR, marker="o", ms=3.5, lw=1.0, label="candidates")
ax.set_xticks(x); ax.set_xlabel("Task class"); ax.set_ylabel("Elements"); ax.legend(loc="upper right", handlelength=1.2); ax.set_ylim(0, 27); panel_letter(ax, "c", dx=-0.3)
ax = axs[1, 1]; rng_ = np.random.default_rng(0)
for j, (fl, lab_, c) in enumerate([(False, "near", C_BP), (True, "far", C_PT)]):
    v = bank[bank.far == fl].ei.values
    ax.scatter(j + rng_.uniform(-0.25, 0.25, len(v)), v, s=2.0, color=c, alpha=0.35, edgecolors="none")
    ax.plot([j - 0.32, j + 0.32], [np.median(v)] * 2, color="black", lw=1.2)
    ax.text(j, 35.5, f"n = {len(v):,}", fontsize=FS, ha="center")
ax.set_xticks([0, 1]); ax.set_xticklabels(["near items", "far items"]); ax.set_ylabel("Item interactivity"); ax.set_ylim(0, 38); ax.set_xlim(-0.6, 1.6); panel_letter(ax, "d", dx=-0.3)
fig.tight_layout(w_pad=1.0, h_pad=1.0); save(fig, "Fig5")
# ---------------- Fig 6: design analysis ----------------
g = pd.read_csv(os.path.join(R, "power2_grid.csv")); a = g[(g.scenario == "alt") & np.isclose(g.delta, 0.30)]
md = pd.read_csv(os.path.join(R, "power2_mdes.csv"))
shades = {0.05: "#9ecae1", 0.15: "#4a90c2", 0.25: "#08306b"}
fig, axs = plt.subplots(1, 2, figsize=(W, 2.5))
ax = axs[0]
for icc, c in shades.items():
    d = a[np.isclose(a.icc, icc)].sort_values("J")
    ax.plot(d.J, d.rej_near, color=c, marker="o", ms=3); ax.plot(d.J, d.rej_far_gated, color=c, ls=":", marker="^", ms=3, lw=1.0)
ax.axhline(0.8, color="#7a7a7a", lw=0.5, ls="--"); ax.set_xticks([16, 24, 32, 40, 48]); ax.set_ylim(0, 1.02)
ax.set_xlabel("Lab classes"); ax.set_ylabel("Power"); panel_letter(ax, "a", dx=-0.25)
ax.text(33.5, 0.76, "near transfer", fontsize=FS, va="top"); ax.text(33, 0.30, "far transfer", fontsize=FS)
ax = axs[1]
for icc, c in shades.items():
    d = md[np.isclose(md.icc, icc)].sort_values("J")
    ax.plot(d.J, d.mdes_near_holm, color=c, marker="o", ms=3, label=f"ICC {icc:.2f}"); ax.plot(d.J, d.mdes_both, color=c, ls="--", lw=0.9)
ax.axhline(0.3, color=C_OR, lw=0.6, ls=":"); ax.text(40.5, 0.31, "SESOI", fontsize=FS, color=C_OR, va="bottom")
ax.set_xticks([16, 24, 32, 40, 48]); ax.set_xlabel("Lab classes"); ax.set_ylabel("Minimum detectable effect (SD)"); ax.set_ylim(0.15, 0.52)
ax.legend(loc="upper right", handlelength=1.4); panel_letter(ax, "b", dx=-0.25)
fig.tight_layout(w_pad=1.2); save(fig, "Fig6")
print("figures written to", OUT)
