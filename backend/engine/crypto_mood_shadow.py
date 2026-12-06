"""Crypto "BTC mood" SHADOW log (2026-12-06, user's yes: "go for option 4"). Changes no trade -- it only records what the mood rule
WOULD have bet, so after 3-6 months we can see whether it beats the live crypto_dip_reversal sizing on real trades.

The rule (research scratch ml_hmmv.py / acct_hmm2.py, 2026-12-06; the only ML idea that beat live at equal worst fall, mostly 2023-24):
- BTC daily (UTC days) -> log return + its 5-day std, standardised on the training days.
- A 3-state Gaussian hidden Markov model is fitted each quarter on the days before the quarter starts (never later data).
- Each dip buy reads the FILTERED state probabilities of the last complete day before it (forward pass only, last 400 days).
- Score = those probabilities x each state's average result of every dip buy (taken alone, live exits, after costs) sold before the quarter.
- Size x0.5 when the score is in the bottom 30% of earlier buys' scores, x1.5 in the top 30%, else x1, on a 5% base risk (live 6%):
  Rs1L 2023-01 -> 2026-12-05 Rs41-58L / worst -71..-73% vs live Rs31.5L / -71%; 2025-26 alone x4.4-5.9 vs live x4.67 -- unproven.
Only difference from the research: the model is our own numpy EM (hmmlearn is not in the live venv) with hmmlearn's init, prior and stop
rule. The 30/70% cutoffs are the research's: earlier buys from 2023 on, each scored by its own quarter's model. Checked 2026-12-06:
same 1,983 buy labels; see tests/test_crypto_mood_shadow.py.

Shadow profit of a live trade = its net profit x size multiple x 5/6 (same trade, different size; ignores the cash and 3x caps and the
different compounding of a separate account). Output: var/cache/crypto_mood_shadow.json (+ one model file per quarter).

    python3 -m engine.crypto_mood_shadow            # refresh the log (nightly step) and print the summary
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from core.paths import CACHE_DIR
from engine.database import DEFAULT_DB_PATH as DB_PATH

ACCOUNT = "CRYPTO_DIP_REVERSAL"
N_STATES, SEED, ITERS, TOL, MIN_COVAR, COVARS_PRIOR = 3, 1, 200, 1e-2, 1e-3, 1e-2
WINDOW_DAYS = 400
LOW_Q, HIGH_Q = 0.3, 0.7
SIZES = (0.5, 1.0, 1.5)
BASE_RISK, LIVE_RISK = 0.05, 0.06
OUT_FILE = CACHE_DIR / "crypto_mood_shadow.json"
MODEL_DIR = CACHE_DIR / "crypto_mood_models"
CANDS_START = "2022-01-01"
FIRST_Q = pd.Timestamp("2023-01-01")                # first quarter whose scores feed later cutoffs (the research's first fold)
QUARTER = pd.offsets.QuarterBegin(startingMonth=1)
MIN_PRIOR = 100


# ---- the model ---------------------------------------------------------------------------------------------------------------------
def _log_dens(X: np.ndarray, means: np.ndarray, covars: np.ndarray) -> np.ndarray:
    """log N(x | mean_k, cov_k) for every row and state -> (T, K)."""
    out = np.empty((len(X), len(means)))
    for k, (m, c) in enumerate(zip(means, covars)):
        L = np.linalg.cholesky(c)
        z = np.linalg.solve(L, (X - m).T)
        out[:, k] = -0.5 * (z ** 2).sum(0) - np.log(np.diag(L)).sum() - 0.5 * X.shape[1] * np.log(2 * np.pi)
    return out


def _forward(logB: np.ndarray, start: np.ndarray, trans: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Scaled forward pass: alpha[t] = P(state_t | x_1..x_t) (the FILTERED probabilities) and the per-step scales."""
    T, K = logB.shape
    B = np.exp(logB - logB.max(1, keepdims=True))
    alpha, c = np.empty((T, K)), np.empty(T)
    a = start * B[0]
    for t in range(T):
        if t:
            a = (alpha[t - 1] @ trans) * B[t]
        c[t] = a.sum()
        alpha[t] = a / c[t]
    return alpha, np.log(c) + logB.max(1)


def fit_hmm(X: np.ndarray, n: int = N_STATES, seed: int = SEED, iters: int = ITERS, tol: float = TOL) -> dict:
    """Baum-Welch for a full-covariance Gaussian HMM, initialised and stopped like hmmlearn 0.3.3's GaussianHMM (checked against it 2026-12-06)."""
    from sklearn.cluster import KMeans
    K, D = n, X.shape[1]
    means = KMeans(n_clusters=K, random_state=seed, n_init=10).fit(X).cluster_centers_
    covars = np.tile(np.cov(X.T) + MIN_COVAR * np.eye(D), (K, 1, 1))
    rs = np.random.RandomState(seed)                               # hmmlearn 0.3.3: random Dirichlet start + transitions, drawn first
    start, trans = rs.dirichlet(np.full(K, 1 / K)), rs.dirichlet(np.full(K, 1 / K), size=K)
    prev = -np.inf
    for _ in range(iters):
        logB = _log_dens(X, means, covars)
        alpha, logc = _forward(logB, start, trans)
        ll = logc.sum()
        if ll - prev < tol:                                        # like hmmlearn: stop before the update once the gain is tiny
            break
        prev = ll
        B = np.exp(logB - logB.max(1, keepdims=True))
        scale = np.exp(logc - logB.max(1))                         # forward scale in the same units as B
        beta = np.ones_like(alpha)
        for t in range(len(X) - 2, -1, -1):
            beta[t] = trans @ (B[t + 1] * beta[t + 1]) / scale[t + 1]
        gamma = alpha * beta
        gamma /= gamma.sum(1, keepdims=True)
        xi = np.zeros((K, K))
        for t in range(len(X) - 1):
            x = alpha[t][:, None] * trans * (B[t + 1] * beta[t + 1])[None, :]
            xi += x / x.sum()
        start = gamma[0] / gamma[0].sum()
        trans = xi / xi.sum(1, keepdims=True)
        w = gamma.sum(0)
        means = (gamma.T @ X) / w[:, None]
        for k in range(K):
            d = X - means[k]
            covars[k] = ((gamma[:, k, None] * d).T @ d + COVARS_PRIOR) / w[k]   # hmmlearn's default prior: +0.01 on EVERY entry
    return {"means": means, "covars": covars, "start": start, "trans": trans}


def filtered(hm: dict, X: np.ndarray) -> np.ndarray:
    """State probabilities of the LAST row given only rows up to it."""
    return _forward(_log_dens(X, hm["means"], hm["covars"]), hm["start"], hm["trans"])[0][-1]


# ---- data ----------------------------------------------------------------------------------------------------------------------------
def btc_features(btc_5m: pd.DataFrame | None = None) -> pd.DataFrame:
    """BTC daily (UTC) log return and its 5-day std; the day's row uses only that day's and earlier closes."""
    if btc_5m is None:
        from markets.crypto.strategies.tf_5min.dip_reversal import strategy as S
        btc_5m = S._read_5m("BTC", usecols=["date", "close"])
    b = btc_5m.set_index("date")["close"].resample("1D").last()
    r = np.log(b).diff()
    F = pd.concat([r, r.rolling(5).std()], axis=1).dropna()
    F.columns = ["r", "v"]
    return F


def solo_exit(o, h, l, cl, mid, i: int, stop: float, target: float, time_bars: int) -> tuple[int, float, str] | None:
    """A buy signalled at bar i's close, filled at bar i+1's open, run alone with the live exits (stop first, target, close above the
    20-bar mid-band -> next open, 24 h time stop). Returns (exit bar, exit price, reason) or None when it cannot be priced yet."""
    e = o[i + 1]
    if not np.isfinite(e):
        return None
    sl, tp = e * (1 - stop), e * (1 + target)
    j0, j1 = i + 1, min(i + 1 + time_bars + 1, len(o) - 1)
    for j in range(j0, j1):
        if not np.isfinite(o[j]):
            continue
        if l[j] <= sl:
            return j, min(o[j], sl), "stop"
        if h[j] >= tp:
            return j, (max(o[j], tp) if j > j0 else tp), "target"
        if j > j0 and np.isfinite(mid[j]) and cl[j] > mid[j] and j + 1 < len(o):
            return j, o[j + 1], "exit"
        if j - j0 >= time_bars:
            return j, cl[j], "time"
    return None


def candidates() -> pd.DataFrame:
    """Every buy the live rule (signal AND open-interest filter) gave since 2022, each taken alone -> coin, t, exit_t, net (after costs)."""
    from markets.crypto.strategies.tf_5min.dip_reversal import strategy as S
    coins = list(S.COINS)
    data = S.load_5m_data(coins)
    rng = pd.date_range(CANDS_START, max(data[c]["date"].max() for c in coins), freq="5min")
    rows = []
    for c in coins:
        d = data[c].set_index("date").reindex(rng)
        pc = (d.close / d.close.shift(12) - 1).to_numpy()
        oi = S.oi_change_1h(c, rng)
        sig = S.entry_signal(d).fillna(False).to_numpy() & ~(np.nan_to_num(oi, nan=-np.inf) > S.OI_SKIP_RATIO * np.abs(pc))
        o, h, l, cl, mid = (d[k].to_numpy() for k in ("open", "high", "low", "close", "bb_mid20"))
        fund, slip = S._funding(c), S.SLIP.get(c, 0.00015)
        for i in np.flatnonzero(sig[:-1]):
            x = solo_exit(o, h, l, cl, mid, i, S.STOPLOSS, S.ROI, S.TIME_STOP_BARS)
            if x is None or not np.isfinite(x[1]):
                continue
            j, px, why = x
            fee = S.MAKER if why == "target" else S.TAKER + slip
            hours = (j - (i + 1)) * 5 / 60
            net = (px - o[i + 1]) / o[i + 1] - (S.TAKER + slip + fee) - float(fund.get(rng[i].normalize(), 0.0)) * hours / 24
            rows.append({"coin": c, "t": rng[i], "exit_t": rng[j], "net": net})
    return pd.DataFrame(rows).sort_values("t").reset_index(drop=True)


# ---- quarterly fit and the size rule ------------------------------------------------------------------------------------------------
def quarter_start(t: pd.Timestamp) -> pd.Timestamp:
    return pd.Timestamp(t).to_period("Q").start_time


class Model:
    def __init__(self, d: dict):
        self.d = d
        self.hm = {k: np.asarray(d[k]) for k in ("means", "covars", "start", "trans")}
        self.mu, self.sd = np.asarray(d["mu"]), np.asarray(d["sd"])

    def probs(self, F: pd.DataFrame, t: pd.Timestamp) -> np.ndarray:
        """Filtered mood of the last complete UTC day before t (no data from t's own day or later)."""
        seq = ((F[F.index < pd.Timestamp(t).normalize()].to_numpy() - self.mu) / self.sd)[-WINDOW_DAYS:]
        return np.full(N_STATES, 1 / N_STATES) if len(seq) < 10 else filtered(self.hm, seq)

    def score(self, F, t) -> float:
        return float(self.probs(F, t) @ np.asarray(self.d["state_net"]))

    def size(self, score: float) -> float:
        return SIZES[0] if score < self.d["lo"] else SIZES[2] if score >= self.d["hi"] else SIZES[1]


def fit_quarter(q: pd.Timestamp, F: pd.DataFrame, cands: pd.DataFrame, prior_scores) -> dict:
    """The model for quarter q from data before q only: HMM on BTC days < q, state results from buys SOLD before q; the 30/70% cutoffs
    from `prior_scores` (earlier buys, each scored by its own quarter's model -- out of sample, as the research did)."""
    tr = F[F.index < q]
    mu, sd = tr.mean().to_numpy(), tr.std().to_numpy()
    hm = fit_hmm((tr.to_numpy() - mu) / sd)
    m = Model({**{k: v.tolist() for k, v in hm.items()}, "mu": mu.tolist(), "sd": sd.tolist(), "state_net": [0.0] * N_STATES, "lo": 0, "hi": 0})
    past = cands[cands.exit_t < q]
    P = {d: m.probs(F, d) for d in set(past.t.dt.normalize())}     # mood depends on the day only
    W = np.array([P[t] for t in past.t.dt.normalize()]).reshape(-1, N_STATES)
    state_net = (W * past.net.to_numpy()[:, None]).sum(0) / np.maximum(W.sum(0), 1e-9)
    s = np.asarray(prior_scores, float)
    lo, hi = (np.quantile(s, LOW_Q), np.quantile(s, HIGH_Q)) if len(s) >= MIN_PRIOR else (-np.inf, np.inf)   # too few: everything x1
    return {**m.d, "state_net": state_net.tolist(), "lo": float(lo), "hi": float(hi), "quarter": str(q.date()),
            "trained_on": f"BTC days before {q.date()}, {len(past)} buys sold before it, cutoffs from {len(s)} earlier scores",
            "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def quarter_scores(m: Model, F: pd.DataFrame, cands: pd.DataFrame, q: pd.Timestamp) -> list[float]:
    """Scores the quarter's own model gives the buys signalled inside that quarter."""
    te = cands[(cands.t >= q) & (cands.t < q + QUARTER)]
    P = {d: m.probs(F, d) for d in set(te.t.dt.normalize())}
    return [float(P[t] @ np.asarray(m.d["state_net"])) for t in te.t.dt.normalize()]


def load_or_fit(q: pd.Timestamp, F, get_cands, model_dir=MODEL_DIR) -> Model:
    """A quarter's model from its file, else fitted (earlier quarters from FIRST_Q first, for the out-of-sample cutoffs) and saved."""
    p = model_dir / f"{q.date()}.json"
    if p.exists():
        return Model(json.loads(p.read_text()))
    prior, e = [], FIRST_Q
    while e < q:
        prior += quarter_scores(load_or_fit(e, F, get_cands, model_dir), F, get_cands(), e)
        e += QUARTER
    d = fit_quarter(q, F, get_cands(), prior)
    model_dir.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, default=float))
    return Model(d)


# ---- the log ------------------------------------------------------------------------------------------------------------------------
def live_trades(db=DB_PATH) -> list[dict]:
    with sqlite3.connect(db) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT trade_id, symbol, entry_dt, exit_dt, net_pnl FROM trades WHERE account_id = ? "
                                           "ORDER BY entry_dt", (ACCOUNT,))]


def _utc(ts: str) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return (t.tz_convert("UTC") if t.tzinfo else t.tz_localize("Asia/Kolkata").tz_convert("UTC")).tz_localize(None)


def build_log(trades: list[dict], F: pd.DataFrame, model_for, now: pd.Timestamp) -> dict:
    """Pure: each live trade with the size the mood rule would have used and its shadow profit; today's mood."""
    rows = []
    for tr in trades:
        t = _utc(tr["entry_dt"]).floor("5min") - pd.offsets.Minute(5)   # the signal candle (filled ~5 s after it closed), as in research
        m = model_for(quarter_start(t))
        s = m.score(F, t)
        mult = m.size(s)
        rows.append({"trade_id": tr["trade_id"], "coin": tr["symbol"], "entry": tr["entry_dt"], "net_pnl": round(tr["net_pnl"], 2),
                     "score": round(s, 5), "size": mult, "shadow_pnl": round(tr["net_pnl"] * mult * BASE_RISK / LIVE_RISK, 2)})
    m = model_for(quarter_start(now))
    s = m.score(F, now)
    p = m.probs(F, now)
    word = {SIZES[0]: "poor", SIZES[1]: "middling", SIZES[2]: "good"}[m.size(s)]
    return {"as_of": str(now), "today": {"mood": word, "would_size": m.size(s), "score": round(s, 5), "state_probs": [round(x, 3) for x in p],
                                         "model_quarter": m.d.get("quarter")},
            "trades": rows, "live_total": round(sum(r["net_pnl"] for r in rows), 2), "shadow_total": round(sum(r["shadow_pnl"] for r in rows), 2),
            "sizes": {str(k): sum(r["size"] == k for r in rows) for k in SIZES},
            "note": "shadow only: no trade was changed. shadow = live net profit x size x 5%/6% base risk"}


def main() -> int:
    F = btc_features()
    cache: dict = {}

    def get_cands():
        if "c" not in cache:
            cache["c"] = candidates()
        return cache["c"]

    models: dict = {}

    def model_for(q):
        if q not in models:
            models[q] = load_or_fit(q, F, get_cands)
        return models[q]

    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    log = build_log(live_trades(), F, model_for, now)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(log, indent=1))
    t = log["today"]
    print(f"BTC mood today: {t['mood']} -> would bet x{t['would_size']} (model {t['model_quarter']})")
    print(f"{len(log['trades'])} live trades: live Rs{log['live_total']:+,.0f}  shadow Rs{log['shadow_total']:+,.0f}  sizes {log['sizes']}")
    return 0


if __name__ == "__main__":
    import engine.config  # noqa: F401  (loads .env)
    sys.exit(main())
