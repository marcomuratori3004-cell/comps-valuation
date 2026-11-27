"""Relative valuation: trading comparables, precedent transactions and the football field.

Trading comps
  EV = market cap + total debt + minority interest - cash
  Multiples: EV/Revenue (LTM, NTM), EV/EBITDA (LTM, NTM), EV/EBIT (NTM), P/E (NTM)
  Summary statistics over the included peer set; outliers are flagged, not deleted.

Precedent transactions
  EV/LTM revenue, EV/LTM EBITDA and 1-day premium paid, with the same statistics.

Implied valuation
  Apply the 25th-75th percentile multiple range to the target metric, bridge EV to equity value
  and divide by diluted shares to get an implied share-price range per method.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

TRADING_MULTIPLES: Dict[str, Tuple[str, str]] = {
    # multiple name: (numerator, target metric)
    "EV / Revenue LTM": ("ev", "revenue_ltm"),
    "EV / Revenue NTM": ("ev", "revenue_ntm"),
    "EV / EBITDA LTM": ("ev", "ebitda_ltm"),
    "EV / EBITDA NTM": ("ev", "ebitda_ntm"),
    "EV / EBIT NTM": ("ev", "ebit_ntm"),
    "P / E NTM": ("share_price", "eps_ntm"),
}

PRECEDENT_MULTIPLES: Dict[str, str] = {
    "EV / LTM Revenue": "revenue_ltm",
    "EV / LTM EBITDA": "ebitda_ltm",
}


@dataclass
class Target:
    name: str
    currency: str
    share_price: float
    week52_low: float
    week52_high: float
    diluted_shares: float
    total_debt: float
    cash: float
    minority_interest: float
    revenue_ltm: float
    revenue_ntm: float
    ebitda_ltm: float
    ebitda_ntm: float
    ebit_ntm: float
    eps_ntm: float
    dcf_range: List[float] | None = None

    @classmethod
    def from_json(cls, path: str | Path) -> "Target":
        return cls(**json.loads(Path(path).read_text()))

    @property
    def ev_to_equity(self) -> float:
        """Subtract from EV to get equity value."""
        return self.total_debt + self.minority_interest - self.cash

    @property
    def enterprise_value(self) -> float:
        return self.share_price * self.diluted_shares + self.ev_to_equity


def load_peers(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["include"] = df["include"].astype(bool)
    df["market_cap"] = df["share_price"] * df["diluted_shares"]
    df["ev"] = df["market_cap"] + df["total_debt"] + df["minority_interest"] - df["cash"]
    for name, (num, den) in TRADING_MULTIPLES.items():
        df[name] = np.where(df[den] > 0, df[num] / df[den], np.nan)   # negative earnings -> NM
    df["EBITDA margin NTM"] = df["ebitda_ntm"] / df["revenue_ntm"]
    df["Revenue growth NTM"] = df["revenue_growth_ntm"]
    df["Net debt / EBITDA LTM"] = (df["total_debt"] - df["cash"]) / df["ebitda_ltm"]
    return df.set_index("ticker")


def load_precedents(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["announced"])
    df["include"] = df["include"].astype(bool)
    for name, den in PRECEDENT_MULTIPLES.items():
        df[name] = df["ev"] / df[den]
    df["Premium paid (1-day)"] = df["premium_1d"]
    return df.sort_values("announced", ascending=False).reset_index(drop=True)


def summary_stats(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    inc = df.loc[df["include"], cols]
    return pd.DataFrame({
        "Maximum": inc.max(),
        "75th percentile": inc.quantile(0.75),
        "Mean": inc.mean(),
        "Median": inc.median(),
        "25th percentile": inc.quantile(0.25),
        "Minimum": inc.min(),
        "Count": inc.count(),
    }).T


def flag_outliers(df: pd.DataFrame, col: str, k: float = 1.5) -> pd.Series:
    """Tukey fences on the full peer set; returns True for outliers."""
    q1, q3 = df[col].quantile([0.25, 0.75])
    iqr = q3 - q1
    return (df[col] < q1 - k * iqr) | (df[col] > q3 + k * iqr)


def _ev_to_price(ev: float, t: Target) -> float:
    return (ev - t.ev_to_equity) / t.diluted_shares


def implied_trading(peers: pd.DataFrame, t: Target, lo_q: float = 0.25, hi_q: float = 0.75) -> pd.DataFrame:
    rows = []
    inc = peers[peers["include"]]
    for name, (num, metric) in TRADING_MULTIPLES.items():
        m_lo, m_med, m_hi = inc[name].quantile([lo_q, 0.5, hi_q])
        base = getattr(t, metric)
        if num == "share_price":
            prices = [m * base for m in (m_lo, m_med, m_hi)]
        else:
            prices = [_ev_to_price(m * base, t) for m in (m_lo, m_med, m_hi)]
        rows.append({"Method": f"Trading comps – {name}", "Metric": base, "Low multiple": m_lo,
                     "Median multiple": m_med, "High multiple": m_hi,
                     "Low price": prices[0], "Median price": prices[1], "High price": prices[2]})
    return pd.DataFrame(rows).set_index("Method")


def implied_precedents(prec: pd.DataFrame, t: Target, lo_q: float = 0.25, hi_q: float = 0.75) -> pd.DataFrame:
    rows = []
    inc = prec[prec["include"]]
    for name, metric in PRECEDENT_MULTIPLES.items():
        m_lo, m_med, m_hi = inc[name].quantile([lo_q, 0.5, hi_q])
        base = getattr(t, metric)
        prices = [_ev_to_price(m * base, t) for m in (m_lo, m_med, m_hi)]
        rows.append({"Method": f"Precedents – {name}", "Metric": base, "Low multiple": m_lo,
                     "Median multiple": m_med, "High multiple": m_hi,
                     "Low price": prices[0], "Median price": prices[1], "High price": prices[2]})
    p_lo, p_med, p_hi = inc["Premium paid (1-day)"].quantile([lo_q, 0.5, hi_q])
    rows.append({"Method": "Precedents – premium paid", "Metric": t.share_price, "Low multiple": p_lo,
                 "Median multiple": p_med, "High multiple": p_hi,
                 "Low price": t.share_price * (1 + p_lo), "Median price": t.share_price * (1 + p_med),
                 "High price": t.share_price * (1 + p_hi)})
    return pd.DataFrame(rows).set_index("Method")


def football_field(peers: pd.DataFrame, prec: pd.DataFrame, t: Target,
                   methods: List[str] | None = None) -> pd.DataFrame:
    """Combine the headline methods into one low/high table for the football-field chart."""
    tr = implied_trading(peers, t)
    pr = implied_precedents(prec, t)
    allm = pd.concat([tr, pr])[["Low price", "Median price", "High price"]]
    keep = methods or ["Trading comps – EV / EBITDA LTM", "Trading comps – EV / EBITDA NTM",
                       "Trading comps – P / E NTM", "Precedents – EV / LTM EBITDA", "Precedents – premium paid"]
    ff = allm.loc[keep].copy()
    if t.dcf_range:
        lo, hi = t.dcf_range
        ff.loc["DCF (WACC / terminal growth sensitivity)"] = [lo, (lo + hi) / 2, hi]
    ff.loc["52-week trading range"] = [t.week52_low, (t.week52_low + t.week52_high) / 2, t.week52_high]
    return ff


def regression(peers: pd.DataFrame, x: str = "Revenue growth NTM", y: str = "EV / EBITDA NTM") -> dict:
    """OLS of a multiple on a fundamental driver over the included set (growth-adjusted valuation)."""
    inc = peers[peers["include"]][[x, y]].dropna()
    slope, intercept = np.polyfit(inc[x], inc[y], 1)
    pred = slope * inc[x] + intercept
    ss_res = float(((inc[y] - pred) ** 2).sum())
    ss_tot = float(((inc[y] - inc[y].mean()) ** 2).sum())
    return {"slope": float(slope), "intercept": float(intercept), "r2": 1 - ss_res / ss_tot, "x": x, "y": y}
