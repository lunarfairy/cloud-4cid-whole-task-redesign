
"""Design analysis for the cluster-randomised comparison (lab classes randomised within site x time-slot strata).
Item-level bounded scores; separate effects for near transfer, design-task functional score (primary family, Holm)
and far transfer (key secondary, tested only if the primary family rejects at least one hypothesis).
Estimand: equal-class-weight average treatment effect on the class-mean posttest score; estimator: class-level ANCOVA
(class mean on treatment, class pretest mean and stratum indicators), t reference with J - 3 - (S - 1) df."""
import numpy as np
from scipy import stats

def _items(rng, eta, n_items, b_mean, b_sd):
    """Sum score of n_items 2PL items for latent eta (shape ...); difficulties and discriminations drawn once."""
    b = rng.normal(b_mean, b_sd, n_items); a = rng.uniform(0.8, 1.6, n_items)
    p = 1.0 / (1.0 + np.exp(-1.7 * a * (eta[..., None] - b)))
    return (rng.random(p.shape) < p).sum(-1).astype(float)

def _ancova(y, x, obs, T, strata, use_strata=True):
    """Class-level ANCOVA per replication. y, x, obs: (R, J, M); T: (R, J); strata: (J,). Returns est, p, df."""
    R, J, M = y.shape
    n = obs.sum(-1); keep = n > 0
    ym = np.where(keep, (y * obs).sum(-1) / np.maximum(n, 1), 0.0)
    xm = np.where(keep, (x * obs).sum(-1) / np.maximum(n, 1), 0.0)
    S = int(strata.max()) + 1
    est = np.full(R, np.nan); pv = np.full(R, np.nan); dfs = np.zeros(R)
    D = np.eye(S)[strata][:, 1:] if (use_strata and S > 1) else np.zeros((J, 0))
    for r in range(R):
        k = keep[r]
        X = np.column_stack([np.ones(k.sum()), T[r, k], xm[r, k], D[k]])
        df = k.sum() - X.shape[1]
        if df < 2 or np.linalg.matrix_rank(X) < X.shape[1]: continue
        XtX = np.linalg.inv(X.T @ X); b = XtX @ X.T @ ym[r, k]; e = ym[r, k] - X @ b
        se = np.sqrt((e @ e) / df * XtX[1, 1]); est[r] = b[1]; pv[r] = 2 * stats.t.sf(abs(b[1] / se), df); dfs[r] = df
    return est, pv, dfs

def simulate(J=40, eff=(0.35, 0.35, 0.21), icc=0.15, reps=2000, seed=0, m_range=(18, 30), attr=0.10, diff_attr=0.0,
             mnar=0.0, class_loss=0.0, tau_sd=0.0, lam=0.8, rho_res=0.5, n_strata=4, use_strata=True,
             n_pre=12, n_near=12, n_far=10, n_design=15, alpha=0.05):
    """eff = (near, design, far) effects in latent-SD units. Returns rejection rates with Monte Carlo SEs."""
    rng = np.random.default_rng(seed)
    M = m_range[1]
    strata = np.arange(J) % n_strata
    # stratified allocation: half of each stratum's classes to the redesign
    T = np.zeros((reps, J))
    for s in range(n_strata):
        idx = np.where(strata == s)[0]
        perm = rng.random((reps, len(idx))).argsort(1)[:, : len(idx) // 2]
        T[np.arange(reps)[:, None], idx[perm]] = 1
    size = rng.integers(m_range[0], m_range[1] + 1, (reps, J))
    exists = np.arange(M)[None, None, :] < size[..., None]
    lost = rng.random((reps, J)) < class_loss
    st_eff = rng.normal(0, 0.3, (reps, n_strata))[:, strata]
    a = rng.normal(0, np.sqrt(icc), (reps, J))
    theta = (a + st_eff)[..., None] + rng.normal(0, np.sqrt(1 - icc), (reps, J, M))
    tau = rng.normal(0, tau_sd, (reps, J)) if tau_sd > 0 else 0.0
    c = rng.normal(0, 1, (reps, J, M))
    lat = {}
    for o, d in zip(("near", "design", "far"), eff):
        u = np.sqrt(rho_res) * c + np.sqrt(1 - rho_res) * rng.normal(0, 1, (reps, J, M))
        lat[o] = lam * theta + np.sqrt(1 - lam ** 2) * u + ((d + tau) * T)[..., None]
    pre = _items(rng, 0.7 * theta + np.sqrt(1 - 0.49) * rng.normal(0, 1, theta.shape), n_pre, 1.0, 0.7)
    y = dict(near=_items(rng, lat["near"], n_near, 0.0, 0.8), far=_items(rng, lat["far"], n_far, 0.4, 0.8),
             design=_items(rng, lat["design"], n_design, -0.3, 1.0) / n_design * 100)
    p_miss = np.clip(attr + diff_attr * T[..., None] - mnar * theta, 0, 1)
    obs_full = exists & ~lost[..., None]
    obs = obs_full & (rng.random(theta.shape) >= p_miss)
    out, P, E = {}, {}, {}
    for o in ("near", "design", "far"):
        est, pv, dfs = _ancova(y[o], pre, obs, T, strata, use_strata)
        est_full, _, _ = _ancova(y[o], pre, exists, T, strata, use_strata)
        P[o] = pv; E[o] = est
        out[f"bias_vs_complete_{o}"] = float(np.nanmean(est - est_full))
        out[f"df_{o}"] = float(np.mean(dfs))
    # Holm over the primary family {near, design}
    p1 = np.minimum(P["near"], P["design"]); p2 = np.maximum(P["near"], P["design"])
    first = p1 < alpha / 2; second = first & (p2 < alpha)
    rej_near = (first & (P["near"] <= P["design"])) | second
    rej_design = (first & (P["design"] < P["near"])) | second
    gate = rej_near | rej_design
    res = dict(rej_near=rej_near, rej_design=rej_design, rej_both=rej_near & rej_design, rej_any=gate,
               rej_far_gated=gate & (P["far"] < alpha), rej_far_alone=P["far"] < alpha,
               rej_near_unadj=P["near"] < alpha)
    for k, v in res.items():
        m = float(np.mean(v)); out[k] = m; out[k + "_mcse"] = float(np.sqrt(m * (1 - m) / reps))
    out["classes_lost_mean"] = float(lost.sum(1).mean()); out["obs_rate"] = float(obs.sum() / exists.sum())
    return out

def mdes_curve(J, icc, deltas, reps=1000, seed=0, target="rej_near", **kw):
    """Smallest common effect (near = design = delta, far = 0.6 delta) with Holm power >= .80 (linear interpolation)."""
    pw = [simulate(J=J, eff=(d, d, 0.6 * d), icc=icc, reps=reps, seed=seed + i, **kw)[target] for i, d in enumerate(deltas)]
    for i in range(1, len(deltas)):
        if pw[i] >= 0.8 > pw[i - 1]:
            return deltas[i - 1] + (0.8 - pw[i - 1]) * (deltas[i] - deltas[i - 1]) / (pw[i] - pw[i - 1]), pw
    return (float("nan") if pw[-1] < 0.8 else deltas[0]), pw
