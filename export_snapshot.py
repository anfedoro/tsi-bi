"""Export the inputs for offline replay of a completed multi-asset notebook run."""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RUN = ROOT / "outputs/multi_asset"
SNAPSHOT = ROOT / "data/decision_snapshot.json"


def export_snapshot():
    manifest = json.loads((RUN / "run_manifest.json").read_text())
    if not manifest["hedges_ready"] or manifest["option_errors"]:
        raise ValueError("Complete the notebook with valid quotes before exporting.")
    positions = pd.read_csv(RUN / "positions.csv").set_index("ticker")
    puts = pd.read_csv(RUN / "selected_puts.csv").set_index("ticker")
    if not positions.index.is_unique or not puts.index.is_unique:
        raise ValueError("Duplicate tickers in the notebook exports.")
    if set(puts.index) != set(positions.index[positions.protect > 0]):
        raise ValueError("Expected one selected quote for each protection request.")
    if not puts.expiry.eq(manifest["selected_expiry"]).all():
        raise ValueError("Quotes must share the valuation horizon.")
    adjusted = {}
    for source in manifest["price_sources"]:
        ticker = source["symbol"]
        key = "|".join([ticker, source["requested_start"], source["requested_end_exclusive"]])
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        prices = pd.read_csv(ROOT / f"data/cache/history_{digest}.csv", index_col="Date")
        if not prices.index.is_unique or not prices.index.is_monotonic_increasing:
            raise ValueError(f"Invalid price dates for {ticker}.")
        prices = prices.loc[:manifest["valuation_date"]]
        if prices.index[-1] != manifest["valuation_date"] or not np.isclose(
            prices.Close.iloc[-1], positions.loc[ticker, "Close (USD)"]
        ):
            raise ValueError(f"Closing price does not match the run for {ticker}.")
        adjusted[ticker] = prices["Adj Close"]
    history = pd.concat(adjusted, axis=1, join="inner").dropna()[positions.index]
    if len(history) < 3 or (history <= 0).any().any() or not np.isfinite(history).all().all():
        raise ValueError("Insufficient or invalid common prices.")
    payload = {key: manifest[key] for key in (
        "valuation_date", "selected_expiry", "capital_usd", "cash_reserve",
        "entry_fee_per_contract_usd", "sector_response_assumptions", "price_sources",
        "option_sources", "shock_grid"
    )}
    payload.update(
        positions=positions.reset_index().to_dict("records"),
        puts=puts.to_dict("index"),
        covariance=history.pct_change().dropna().cov().mul(252).to_dict(),
        history={"dates": history.index.tolist(), "tickers": history.columns.tolist(),
                 "values": history.round(6).values.tolist()},
        history_start=history.index[0], common_observations=len(history)
    )
    content = json.dumps(payload, indent=2, allow_nan=False)
    SNAPSHOT.parent.mkdir(exist_ok=True)
    SNAPSHOT.with_suffix(".tmp").write_text(content + "\n")
    SNAPSHOT.with_suffix(".tmp").replace(SNAPSHOT)


if __name__ == "__main__":
    export_snapshot()
