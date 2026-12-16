"""Scenario accounting for a dated portfolio and option snapshot."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA = json.loads((Path(__file__).parent / "data/decision_snapshot.json").read_text())
POSITIONS = pd.DataFrame(DATA["positions"]).set_index("ticker")
PUTS = pd.DataFrame.from_dict(DATA["puts"], orient="index")
GRID = np.asarray(DATA["shock_grid"])
CAPITAL = DATA["capital_usd"]
RESERVE = CAPITAL * DATA["cash_reserve"]
STRATEGIES = {"No hedge": 0, "Half target": 0.5, "Target cover": 1}


def compare(weights, coverage, shock, loss_limit, budget, snapshot=DATA):
    """Percent inputs set equity weights, share coverage and a single signed shock."""
    positions = pd.DataFrame(snapshot["positions"]).set_index("ticker").loc[POSITIONS.index]
    puts = pd.DataFrame.from_dict(snapshot["puts"], orient="index").loc[PUTS.index]
    weights = np.asarray(weights, dtype=float) / 100
    coverage = np.asarray(coverage, dtype=float) / 100
    if (not np.isfinite(weights).all() or min(weights) < 0
            or not np.isclose(sum(weights), 1, rtol=0, atol=1e-8)):
        raise ValueError("Equity weights must be non-negative and add up to 100%.")
    if not np.isfinite(coverage).all() or min(coverage) < 0 or max(coverage) > 1:
        raise ValueError("Each share coverage target must be between 0% and 100%.")
    if budget is None or not 0 <= budget <= RESERVE:
        raise ValueError(f"Set an entry budget between $0 and ${RESERVE:,.0f}.")
    if loss_limit is None or not 0 <= loss_limit <= CAPITAL:
        raise ValueError("The loss limit must be between zero and the starting capital.")
    if shock is None or not GRID.min() * 100 <= shock <= GRID.max() * 100:
        raise ValueError("Set a reference shock inside the displayed range.")

    # Append the chosen point so the table is exact even between grid points.
    shocks = np.append(GRID, shock / 100)
    amounts = (CAPITAL - RESERVE) * weights
    spot = positions["Close (USD)"]
    shares = pd.Series(amounts / spot, index=positions.index)
    response = positions.sector.map(snapshot["sector_response_assumptions"])
    terminal = pd.DataFrame((1 + shocks[:, None] * response.to_numpy()) * spot.to_numpy(),
                            columns=positions.index)
    baseline = (terminal * shares).sum(axis=1) + RESERVE - CAPITAL
    quotes = puts.index
    paths, rows, details = {}, [], []
    for name, scale in STRATEGIES.items():
        counts = np.floor(shares.loc[quotes] * coverage * scale / 100).astype(int)
        cost = float((counts * (100 * puts.get("premium", puts.ask) + snapshot["entry_fee_per_contract_usd"])).sum())
        payout = ((puts.strike - terminal[quotes]).clip(lower=0) * counts * 100).sum(axis=1)
        pnl = baseline + payout - cost
        point = float(pnl.iloc[-1])
        if scale and counts.sum() == 0:
            status = "Zero contracts"
        elif cost > budget:
            status = "Over budget"
        elif point < -loss_limit - 1e-6:
            status = "Loss limit exceeded"
        else:
            status = "Meets both limits"
        rows.append(dict(name=name, cost=cost, pnl=point, margin=loss_limit + point, status=status))
        if cost <= budget and (not scale or counts.sum()):
            paths[name] = pnl.iloc[:-1].to_numpy()
        if scale:
            for symbol, count in counts.items():
                actual = 10000 * count / shares[symbol] if shares[symbol] else 0
                details.append([name, symbol, count, actual, puts.loc[symbol, "strike"]])
    covariance = pd.DataFrame(snapshot["covariance"]).loc[positions.index, positions.index]
    invested_weights = amounts / CAPITAL
    marginal = covariance @ invested_weights
    variance = invested_weights @ marginal
    risk = pd.DataFrame({"Capital": 100 * invested_weights,
                         "Volatility": 100 * invested_weights * marginal / variance,
                         "group": positions.sector}).groupby("group").sum()
    return rows, paths, details, risk.sort_values("Volatility")
