"""CLI: python -m comps --peers data/peers.csv --precedents data/precedents.csv --target examples/target.json"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .model import (TRADING_MULTIPLES, PRECEDENT_MULTIPLES, Target, flag_outliers, football_field,
                    implied_precedents, implied_trading, load_peers, load_precedents, regression, summary_stats)

TITLE = Font(size=12, bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="1F3864")
SUB = PatternFill("solid", fgColor="D9E1F2")
GREY = Font(color="808080", italic=True)


def _fmt(col: str) -> str:
    if col.startswith(("EV /", "P /", "Net debt /")) or "multiple" in col:
        return '0.0"x"'
    if "margin" in col or "growth" in col.lower() or "Premium" in col:
        return "0.0%"
    if "price" in col.lower():
        return "#,##0.00"
    return "#,##0"


def _sheet(wb, title: str, df: pd.DataFrame, header: str, excluded: pd.Series | None = None) -> None:
    ws = wb.create_sheet(title)
    ws.cell(row=1, column=1, value=header).font = TITLE
    cols = [df.index.name or ""] + list(df.columns)
    for j in range(1, len(cols) + 1):
        ws.cell(row=1, column=j).fill = FILL
    for j, c in enumerate(cols, 1):
        cell = ws.cell(row=2, column=j, value=str(c))
        cell.font, cell.fill = Font(bold=True), SUB
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, (idx, row) in enumerate(df.iterrows(), 3):
        ws.cell(row=i, column=1, value=str(idx)).font = Font(bold=True)
        for j, (c, v) in enumerate(row.items(), 2):
            cell = ws.cell(row=i, column=j, value=None if pd.isna(v) else (v if isinstance(v, str) else float(v)))
            cell.number_format = _fmt(str(c))
            if excluded is not None and bool(excluded.get(idx, False)):
                cell.font = GREY
    ws.row_dimensions[2].height = 30
    ws.column_dimensions["A"].width = 34
    for j in range(2, len(cols) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 14


def _football(ff: pd.DataFrame, t: Target, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 0.6 * len(ff) + 1.6))
    y = range(len(ff))[::-1]
    for yi, (label, row) in zip(y, ff.iterrows()):
        color = "#8EA9DB" if "52-week" in label else "#548235" if "DCF" in label else "#1F3864"
        ax.barh(yi, row["High price"] - row["Low price"], left=row["Low price"], color=color, height=0.55)
        ax.text(row["Low price"] - 0.3, yi, f"{row['Low price']:.2f}", va="center", ha="right", fontsize=8)
        ax.text(row["High price"] + 0.3, yi, f"{row['High price']:.2f}", va="center", ha="left", fontsize=8)
    ax.axvline(t.share_price, color="#C00000", linestyle="--", linewidth=1)
    ax.text(t.share_price, -0.75, f"Current {t.share_price:.2f}", color="#C00000", fontsize=8, ha="center")
    ax.set_yticks(list(y), list(ff.index), fontsize=9)
    ax.set_ylim(-1.1, len(ff) - 0.4)
    ax.set_xlabel(f"Implied share price ({t.currency})")
    ax.set_title(f"{t.name} – valuation football field (25th–75th percentile)", fontsize=11, weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    lo, hi = ff["Low price"].min(), ff["High price"].max()
    ax.set_xlim(lo - (hi - lo) * 0.12, hi + (hi - lo) * 0.12)
    fig.tight_layout()
    fig.savefig(out / "football_field.png", dpi=150)
    plt.close(fig)


def _regression_chart(peers: pd.DataFrame, reg: dict, t: Target, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    inc, exc = peers[peers["include"]], peers[~peers["include"]]
    ax.scatter(inc[reg["x"]], inc[reg["y"]], color="#1F3864")
    ax.scatter(exc[reg["x"]], exc[reg["y"]], color="#BFBFBF", label="excluded")
    for tk, r in peers.iterrows():
        ax.annotate(tk, (r[reg["x"]], r[reg["y"]]), textcoords="offset points", xytext=(4, 4), fontsize=8)
    xs = pd.Series([inc[reg["x"]].min(), inc[reg["x"]].max()])
    ax.plot(xs, reg["slope"] * xs + reg["intercept"], color="#C00000",
            label=f"y = {reg['slope']:.1f}x + {reg['intercept']:.1f}   R² = {reg['r2']:.2f}")
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_xlabel("NTM revenue growth")
    ax.set_ylabel("EV / NTM EBITDA (x)")
    ax.set_title("Growth-adjusted valuation regression", fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "regression.png", dpi=150)
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser(description="Trading comps, precedent transactions and football field")
    p.add_argument("--peers", default="data/peers.csv")
    p.add_argument("--precedents", default="data/precedents.csv")
    p.add_argument("--target", default="examples/target.json")
    p.add_argument("--out", default="output")
    args = p.parse_args()

    t = Target.from_json(args.target)
    peers, prec = load_peers(args.peers), load_precedents(args.precedents)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    mult_cols = list(TRADING_MULTIPLES)
    peers["Outlier (EV/EBITDA NTM)"] = flag_outliers(peers, "EV / EBITDA NTM")
    view = peers[["name", "market_cap", "ev"] + mult_cols + ["Revenue growth NTM", "EBITDA margin NTM",
                                                            "Net debt / EBITDA LTM"]]
    view = view.rename(columns={"market_cap": "Market cap", "ev": "Enterprise value", "name": "Company"})
    stats = summary_stats(peers, mult_cols + ["Revenue growth NTM", "EBITDA margin NTM"])

    pd.set_option("display.width", 220)
    print(f"\nTrading comparables (excluded: {', '.join(peers.index[~peers['include']]) or 'none'})\n")
    print(view.drop(columns=["Company"]).to_string(float_format=lambda x: f"{x:,.2f}"))
    print("\n" + stats.to_string(float_format=lambda x: f"{x:,.2f}"))
    pstats = summary_stats(prec, list(PRECEDENT_MULTIPLES) + ["Premium paid (1-day)"])
    print("\nPrecedent transactions\n" + pstats.to_string(float_format=lambda x: f"{x:,.2f}"))

    ff = football_field(peers, prec, t)
    print(f"\nFootball field – {t.name} (current {t.share_price:.2f})")
    print(ff.to_string(float_format=lambda x: f"{x:,.2f}"))

    reg = regression(peers)
    implied_mult = reg["slope"] * (t.revenue_ntm / t.revenue_ltm - 1) + reg["intercept"]
    implied_px = (implied_mult * t.ebitda_ntm - t.ev_to_equity) / t.diluted_shares
    print(f"\nRegression EV/NTM EBITDA on growth: R² {reg['r2']:.2f}; target growth "
          f"{t.revenue_ntm / t.revenue_ltm - 1:.1%} -> {implied_mult:.1f}x -> {implied_px:.2f} per share")

    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Trading comps", view, "Trading comparables (grey = excluded from statistics)",
           excluded=~peers["include"])
    _sheet(wb, "Comps stats", stats, "Summary statistics – included peers")
    pv = prec.set_index("target")[["announced", "acquirer", "ev", "EV / LTM Revenue", "EV / LTM EBITDA",
                                   "Premium paid (1-day)"]].copy()
    pv["announced"] = pv["announced"].dt.strftime("%Y-%m-%d")
    pv.index.name = "Target"
    _sheet(wb, "Precedents", pv, "Precedent transactions")
    _sheet(wb, "Precedent stats", pstats, "Precedent statistics")
    implied = pd.concat([implied_trading(peers, t), implied_precedents(prec, t)])
    _sheet(wb, "Implied valuation", implied, f"{t.name} – implied share price by method")
    _sheet(wb, "Football field", ff, "Football field summary")
    wb.save(out / "comps_valuation.xlsx")

    _football(ff, t, out)
    _regression_chart(peers, reg, t, out)
    print(f"\nWrote {out / 'comps_valuation.xlsx'}, football_field.png and regression.png")


if __name__ == "__main__":
    main()
