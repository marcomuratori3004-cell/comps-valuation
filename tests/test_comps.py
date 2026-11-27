import math
from pathlib import Path

import pytest

from comps.model import (Target, flag_outliers, football_field, implied_precedents, implied_trading,
                         load_peers, load_precedents, regression, summary_stats)

ROOT = Path(__file__).parents[1]


@pytest.fixture
def peers():
    return load_peers(ROOT / "data" / "peers.csv")


@pytest.fixture
def prec():
    return load_precedents(ROOT / "data" / "precedents.csv")


@pytest.fixture
def target():
    return Target.from_json(ROOT / "examples" / "target.json")


def test_enterprise_value_formula(peers):
    r = peers.loc["ALPH"]
    assert math.isclose(r["ev"], r["share_price"] * r["diluted_shares"] + r["total_debt"]
                        + r["minority_interest"] - r["cash"])


def test_excluded_peers_not_in_stats(peers):
    s = summary_stats(peers, ["EV / EBITDA NTM"])
    assert s.loc["Count", "EV / EBITDA NTM"] == peers["include"].sum()
    assert s.loc["Maximum", "EV / EBITDA NTM"] < peers.loc["HLIX", "EV / EBITDA NTM"]


def test_high_growth_name_is_flagged_outlier(peers):
    assert flag_outliers(peers, "EV / EBITDA NTM")["HLIX"]


def test_implied_price_round_trip(peers, target):
    """Applying the target's own current multiple must give back the current share price."""
    own = target.enterprise_value / target.ebitda_ltm
    implied = (own * target.ebitda_ltm - target.ev_to_equity) / target.diluted_shares
    assert math.isclose(implied, target.share_price)


def test_ranges_are_ordered(peers, prec, target):
    for df in (implied_trading(peers, target), implied_precedents(prec, target)):
        assert (df["Low price"] <= df["Median price"]).all()
        assert (df["Median price"] <= df["High price"]).all()


def test_precedents_trade_above_trading_comps(peers, prec, target):
    """Control premium: precedent EV/LTM EBITDA should exceed trading EV/LTM EBITDA."""
    tr = implied_trading(peers, target).loc["Trading comps – EV / EBITDA LTM", "Median multiple"]
    pr = implied_precedents(prec, target).loc["Precedents – EV / LTM EBITDA", "Median multiple"]
    assert pr > tr


def test_football_field_includes_dcf_and_52w(peers, prec, target):
    ff = football_field(peers, prec, target)
    assert "52-week trading range" in ff.index
    assert ff.loc["DCF (WACC / terminal growth sensitivity)", "Low price"] == target.dcf_range[0]


def test_regression_positive_slope(peers):
    reg = regression(peers)
    assert reg["slope"] > 0 and 0 <= reg["r2"] <= 1
