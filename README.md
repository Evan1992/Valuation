# Valuation

Intrinsic valuation engine for finding undervalued companies.

A valuation is a pure function: `value = model(company_snapshot, assumptions)`.
Data, assumptions and models are kept separate so you can change any knob and
recompute instantly, swap models, and (later) let an AI propose assumptions.

## Setup

```bash
uv sync                      # core
uv sync --extra prices       # + yfinance for live prices (otherwise pass --price)
export SEC_USER_AGENT="Your Name your@email.com"   # SEC requires contact info (see below)
```

### SEC User-Agent (required)

Company financials come from SEC EDGAR, the U.S. Securities and Exchange
Commission's free database of public-company filings (10-K annual and 10-Q
quarterly reports). EDGAR needs no account or API key, but the SEC's
[fair access policy](https://www.sec.gov/os/accessing-edgar-data) requires every
automated request to identify who is making it via the HTTP `User-Agent` header,
so they can contact you instead of blocking you. A name and email is enough; it
is not verified and is only sent to the SEC.

Without it, commands that fetch data fail with:

```
error: SEC requires a User-Agent with contact info.
```

Set it for the current shell, or add it to `~/.zshrc` to make it permanent:

```bash
export SEC_USER_AGENT="Your Name your@email.com"
echo 'export SEC_USER_AGENT="Your Name your@email.com"' >> ~/.zshrc
```

The SEC also limits clients to about 10 requests per second. Responses are cached
(see below), so a valuation makes only a few requests per company per day.

## Usage

```bash
uv run valuation snapshot AAPL                       # normalized financials from SEC EDGAR
uv run valuation value AAPL                          # FCFF DCF with layered assumptions
uv run valuation value AAPL --scenario bear --projections
uv run valuation value AAPL --set revenue_growth=0.08 --set target_operating_margin=0.32 --save
uv run valuation reverse AAPL --solve-for revenue_growth   # what growth does the price imply?
uv run valuation sensitivity AAPL                    # WACC x terminal growth table
uv run pytest
```

## Assumptions: where each knob comes from

Layers, each overriding the previous (the `value` output shows the source of every value):

1. Schema defaults (`valuation/engine/models/fcff_dcf.py`)
2. `config/macro.yaml`: risk-free rate (auto from FRED 10Y Treasury), equity risk premium, tax
3. `config/sectors.yaml`: `default`, then the company's sector (mapped from SIC code)
4. Derived from financials: current margin, effective tax rate, 3y revenue CAGR
5. `config/companies/<TICKER>.yaml`: your per-company views
6. `config/scenarios.yaml`: `--scenario bear|bull|high_rates` (supports `{add: x}` / `{mul: x}`)
7. `--set key=value`

## Layout

```
valuation/
  data/         snapshot.py (CompanySnapshot), xbrl.py (SEC facts -> snapshot), sectors.py,
                builder.py, cache.py, providers/{edgar,fred,prices,http}.py
  engine/       base.py (ValuationModel protocol), result.py, registry.py,
                models/fcff_dcf.py, components/wacc.py, reverse.py, sensitivity.py
  assumptions/  resolver.py (layered config + provenance)
  service.py    value_company(), save_run(); shared by CLI / UI / screener
  ui/cli.py
config/         macro.yaml, sectors.yaml, scenarios.yaml, companies/
```

Cache lives in `~/.cache/valuation` (override with `VALUATION_CACHE_DIR`).

## Known simplifications

- Income items use the latest fiscal year, not trailing twelve months.
- Debt excludes operating leases; no minority interests, options or NOL carry-forwards.
- Sector betas and sales-to-capital ratios in `config/sectors.yaml` are placeholders;
  replace them with Damodaran's current industry data.
- Not suitable for banks/insurers (the model warns).

## Roadmap

1. ~~Data layer, FCFF DCF, reverse DCF, layered assumptions, CLI~~
2. Streamlit app: sliders per assumption, live revaluation, sensitivity heatmap
3. Young-growth model (failure probability, sales-to-capital driven), mature/DDM, multiples;
   lifecycle classification and per-lifecycle model weights
4. AI valuer (Claude, Batch API): independent valuation + proposed assumptions fed to the engine
5. Screener over a universe, ranking by margin of safety, Monte Carlo value distributions
6. Results store (SQLite/DuckDB) and backtesting with point-in-time snapshots
