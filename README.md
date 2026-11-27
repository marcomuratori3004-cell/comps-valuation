# Comparable Companies & Precedent Transactions

Relative valuation toolkit – **trading comps**, **precedent transactions** and the
**football field** chart that closes every pitch-book valuation section.

![Football field](output/football_field.png)

## Features

* **Trading comps** from a simple CSV: market cap, enterprise value (debt + minorities − cash),
  EV/Revenue, EV/EBITDA, EV/EBIT (LTM and NTM) and P/E, plus growth, margin and leverage benchmarks
* **Summary statistics** – max, 75th percentile, mean, median, 25th percentile, min – over an
  editable `include` flag, so outliers stay visible but out of the statistics
* **Outlier detection** with Tukey fences
* **Precedent transactions** – EV/LTM Revenue, EV/LTM EBITDA and 1-day premiums paid
* **Implied valuation** – 25th–75th percentile range applied to the target, bridged from EV to
  equity value to diluted share price
* **Football field** combining trading comps, precedents, premiums paid, the DCF range and the
  52-week trading range
* **Growth-adjusted regression** of EV/NTM EBITDA on NTM revenue growth

![Regression](output/regression.png)

## Quick start

```bash
pip install -r requirements.txt
python -m comps --peers data/peers.csv --precedents data/precedents.csv --target examples/target.json
python -m pytest -q
```

```
Football field – Northwind Industrials (illustrative) (current 27.40)
                                          Low price  Median price  High price
Trading comps – EV / EBITDA LTM               25.81         26.68       29.38
Trading comps – EV / EBITDA NTM               26.56         27.57       29.24
Trading comps – P / E NTM                     23.91         24.73       25.29
Precedents – EV / LTM EBITDA                  28.80         30.80       31.38
Precedents – premium paid                     34.39         35.35       36.44
DCF (WACC / terminal growth sensitivity)      24.00         28.95       33.90
52-week trading range                         22.10         26.95       31.80
```

The DCF range comes from the sensitivity table of the companion
DCF valuation model (`dcf-valuation-model` repository) on the same illustrative company.

## Data format

`data/peers.csv` – one row per peer: price, diluted shares, debt, cash, minorities, LTM/NTM
revenue and EBITDA, NTM EBIT and EPS, NTM growth and an `include` flag (1/0).
`data/precedents.csv` – announcement date, acquirer, target, EV, LTM revenue / EBITDA, 1-day
premium and `include`. Swap in real data from company filings or a data provider (Capital IQ,
FactSet, Bloomberg) and rerun.

## Excel output

`output/comps_valuation.xlsx` – comps table (excluded peers greyed out), statistics, precedents,
implied valuation by method and the football-field summary.

All companies and figures are fictitious.
