# Portfolio Hedge Lab

A decision dashboard for a portfolio manager comparing equity protection against a client loss limit at one expiry stress and an entry budget.

## Open the interactive website

[Portfolio Hedge Lab on GitHub Pages](https://anfedoro.github.io/tsi-bi/) runs directly in a browser. Select **Historical replay** or **Latest Yahoo snapshot**, change the budget, then compare the three strategies. **Edit portfolio** changes the allocation and coverage. Switch between **Selected shock** for losses and costs and **All shocks** for the three payoff curves, including over-budget proposals. **Exposure** shows historical risk contributions. **Price history** follows an unhedged allocation. **Data & method** explains the price inputs and assumptions.

## Present the case

[Open the eight slides](https://anfedoro.github.io/tsi-bi/web/presentation.html#1) or [download the PDF](https://anfedoro.github.io/tsi-bi/web/Hedge-Lab-TSI.pdf). Use the left and right arrow keys or the slide buttons. Click any chart to open its demonstration. **Back to slide** returns to the same point in the talk. Slides 1-7 use the archived case. Slide 8 opens the latest available market snapshot.

Run `uv run build_presentation.py` to recreate both versions from the shared slide content and the archived price series. The TSI logo and two-tone bands follow the university presentation template.

## Website data

The website runs the scenario equations in `web/model.mjs`. Its GitHub Actions workflow requests new Yahoo data every 15 minutes on weekdays between 13:07 and 21:52 UTC. Runs can be delayed. **Check for updates** reads the latest published snapshot. The page also checks for updates every five minutes while visible in Yahoo mode. The market bar time and retrieval time identify the data actually displayed. Scheduled failures leave the last successful deployment in place.

The local Python app can request Yahoo prices directly. Both versions use a hypothetical client mandate, historical covariance and deterministic expiry payoffs. There is no trained forecasting model. Change the shock on **Decision** and open **Data & method** to follow the calculation from stock prices to the target hedge's net result.

Both dashboards select the nearest usable standard put within 5% of the target strike at the first common expiry at least 30 days ahead. If Yahoo reports no usable ask for that strike, the last trade from the same New York session serves as an estimate. The dashboard identifies these estimates. They may differ from executable prices. When a matching option is missing, the website updates equity history and exposure but withholds the hedge comparison.

## Run the dashboard

On macOS, double-click **Start Portfolio Hedge Lab.command** to open the local website. Python dependencies are managed by uv. The terminal window hosts the site; Ctrl+C stops it. Alternatively, start it from the project folder:

```sh
uv sync --inexact
uv run --no-sync python app.py
```

Open [Portfolio Hedge Lab](http://127.0.0.1:8050/). The included dated snapshot runs offline after dependency installation. Change the reference shock, loss limit, budget, equity weights and coverage of the quoted holdings. Press Tab or Enter after editing. All comparisons use the same starting capital and cash reserve. The banner selects the lowest-cost qualifying choice among the three proposals. The specified loss limit applies to one stress at expiry.

## Explore the two modes in local Dash

- **Historical replay** loads the archived equity and option inputs with no network request. The observed-history chart opens on six months of adjusted daily prices. Choose another range or edit the starting allocation to see how an unhedged buy-and-hold portfolio would have moved over that window.
- **Latest from Yahoo Finance** retrieves regular-session 5-minute equity bars, adjusted daily histories and new put quotes for the configured symbols. The default history view follows the latest common session. The source panel shows the common bar time in New York and retrieval time in UTC. The timer polls every five minutes while selected; the refresh button can request an earlier check (30-second minimum between attempts). Prices can be delayed or belong to the previous session.
- The refreshed calculation uses the latest common equity bar, the earliest shared listed expiry at least 30 calendar days ahead, and the valid standard USD put nearest each target strike. Daily covariance excludes the intraday valuation day. Quote and bar times within a trading session can differ. The decision explanation compares the unhedged outcome, the gross payout, the entry cost and the net effect. Each refresh evaluates a new proposal using the same inputs for capital, weights and coverage.
- If Yahoo omits usable option quotes, the observed equity history remains available and the app explains why the hedge comparison is unavailable. On an equity refresh failure it labels the previous successful market snapshot if one exists. Changing weights and thresholds uses the displayed snapshot without making another Yahoo request.

Data interfaces: [yfinance Ticker](https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html) and [Dash live updates](https://dash.plotly.com/live-updates).

## Research notebooks

Start with
`notebooks/02_multi_asset_hedge_lab.ipynb` for the multi-company prototype.
`notebooks/01_portfolio_hedge_lab.ipynb` retains the initial single-underlying example.

## Run the notebook

```sh
uv sync --inexact
uv run jupyter lab
```

Select the project `.venv` kernel, edit the notebook's configuration cell and run
all cells. The first run downloads Yahoo Finance data through yfinance. Later runs
reuse local snapshots unless `REFRESH_DATA` is enabled. Snapshot retrieval times,
price coverage and option expiry are displayed in the notebook. Cached market
data and exports are ignored by Git.

## Prototype scope

- Manually specified, long-only USD equity/ETF portfolio, sector labels and a cash reserve.
- Demonstration companies across technology, utilities and healthcare. Edit the
  configuration table to change tickers, weights, protection fractions and strike ratios.
- Historical buy-and-hold total-return proxy using adjusted closing prices.
- Sector concentration and covariance-based volatility contributions at the
  configured weights, explicitly distinguished from drifting buy-and-hold weights.
- Current protective-put quotes for multiple selected holdings, using the quoted
  ask and explicit transaction-cost assumptions.
- Deterministic portfolio scenarios at option expiry, with manually specified
  sector responses to a reference price shock and integer option contracts.
- Equal starting capital and the same underlying holdings across hedge choices.
- Unhedged, half-requested and requested protection, subject to a shared cash budget.

All selected puts must share one expiry. Automatic selection intersects the
available expiries of every protected holding; `EXPIRY` can specify a shared date.
Unavailable requested quotes block the complete hedge comparison rather than
silently dropping a holding. Over-budget and zero-contract alternatives are
identified in the output. Raw put quotes and provenance remain in the local cache.

Exports from the multi-company notebook are saved to `outputs/multi_asset/`,
including positions, risk and sector contributions, selected options, contract
counts, strategy comparisons, scenario P&L and a run manifest.

Historical portfolio diagnostics and current option-expiry scenarios use different
time frames. The notebook does not backtest current option quotes on past dates,
fit an ML model, forecast future prices, or calculate pre-expiry option values.
Reported scenario minima are minima over the configured grid, not VaR or maximum
possible losses. A put protects only its underlying holding. Yahoo quotes may be
delayed or asynchronous; snapshot retrieval time is not quote time.

## Sources

- [yfinance API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.Ticker.html)
- [Fidelity: protective put](https://www.fidelity.com/learning-center/investment-products/options/options-strategy-guide/protective-put)
- Local coursework specifications: independently selected project, stakeholder
  decision, source evaluation and reproducible implementation evidence.

Working notebook commentary is in Russian. Code, chart labels and this README are
in English. Index hedges, collars and pre-expiry valuation are outside the implemented scope.

To rebuild the app snapshot, run the multi-asset notebook with at least one protected holding and valid quotes at a common expiry, then run `uv run --no-sync python export_snapshot.py` and restart Dash. For a fresh market snapshot, also update the exclusive history end date and refresh the price and option caches together. The checked-in demo is an archived 16 October decision, including an already elapsed expiry. No live feed is needed during assessment.

The implementation was developed with assistance from OpenAI Codex for this Business Intelligence and Data Visualisation project.
