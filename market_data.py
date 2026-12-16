"""Retrieve a consistent Yahoo market snapshot for the configured US equity universe."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yfinance as yf

from hedge_model import DATA, POSITIONS, PUTS

EASTERN = ZoneInfo("America/New_York")
CACHE = Path(__file__).resolve().parent / "data/cache/yfinance"
_lock = Lock()
_last_good = None
_last_attempt = float("-inf")
_last_error = ""


def price_series(frame, column, symbol):
    if frame.empty or column not in frame:
        raise ValueError(f"No {column} price series for {symbol}.")
    values = frame[column].dropna().sort_index()
    if values.empty or not values.index.is_unique or not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError(f"Invalid {column} observations for {symbol}.")
    return values.rename(symbol)


def prices(symbol):
    ticker = yf.Ticker(symbol)
    daily = price_series(ticker.history(period="2y", interval="1d", auto_adjust=False,
                                        timeout=10), "Adj Close", symbol)
    intraday = price_series(ticker.history(period="5d", interval="5m", auto_adjust=False,
                                           timeout=10), "Close", symbol)
    daily.index = daily.index.tz_convert(EASTERN).normalize()
    intraday.index = intraday.index.tz_convert(EASTERN)
    return daily, intraday


def pack(frame, fmt):
    return {"dates": frame.index.strftime(fmt).tolist(), "tickers": frame.columns.tolist(),
            "values": frame.round(6).values.tolist()}


def select_put(frame, symbol, expiry, spot, market_day):
    """Keep the requested protection level even when Yahoo omits bid/ask."""
    target = spot * POSITIONS.loc[symbol, "strike_ratio"]
    prefix = symbol + expiry.replace("-", "")[2:] + "P"
    valid = frame.loc[(frame.contractSize == "REGULAR") & (frame.currency == "USD")
                      & frame.contractSymbol.str.startswith(prefix)
                      & ((frame.strike - target).abs() <= 0.05 * target)].copy()
    valid["distance"] = (valid.strike - target).abs()
    for row in valid.sort_values(["distance", "strike"]).itertuples():
        quoted = (np.isfinite([row.ask, row.bid]).all()
                  and 0 <= row.bid <= row.ask and 0 < row.ask <= row.strike)
        if not quoted and not (pd.notna(row.lastTradeDate)
                               and row.lastTradeDate.tz_convert(EASTERN).date() == market_day
                               and 0 < row.lastPrice <= row.strike):
            continue
        return dict(contractSymbol=row.contractSymbol, expiry=expiry, strike=float(row.strike),
                    bid=float(row.bid) if quoted else None, ask=float(row.ask) if quoted else None,
                    premium=float(row.ask if quoted else row.lastPrice),
                    basis="Ask" if quoted else "Last trade",
                    trade_utc=None if quoted else row.lastTradeDate.isoformat(),
                    fetched_utc=datetime.now(timezone.utc).isoformat())
    raise ValueError(f"{symbol}: no ask or same-session trade within 5% of the target strike.")


def option_quotes(spots, market_day, today):
    tickers = {s: yf.Ticker(s) for s in PUTS.index}
    earliest = today + timedelta(days=30)
    common = set.intersection(*(set(t.options) for t in tickers.values()))
    expiry = next((e for e in sorted(common) if e >= earliest.isoformat()), None)
    if not expiry:
        raise ValueError("No common quoted expiry at least 30 days from today.")
    selected = {}
    for symbol, ticker in tickers.items():
        chain = ticker.option_chain(expiry)
        timestamp = (chain.underlying or {}).get("regularMarketTime")
        if not timestamp or datetime.fromtimestamp(timestamp, EASTERN).date() != market_day:
            raise ValueError(f"{symbol}: put chain and equity bar refer to different trading sessions.")
        frame = chain.puts
        if frame is None or frame.empty:
            raise ValueError(f"{symbol}: empty put chain.")
        selected[symbol] = select_put(frame, symbol, expiry, spots[symbol], market_day)
    return expiry, selected


def fetch_market():
    yf.set_tz_cache_location(str(CACHE))
    # Initialize yfinance's shared SQLite files before concurrent reads on a fresh runner.
    first, *remaining = POSITIONS.index
    series = [prices(first)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        series.extend(pool.map(prices, remaining))
    daily, bars = [pd.concat(cols, axis=1, join="inner").dropna() for cols in zip(*series)]
    if bars.empty or any(intra.index[-1].date() != bars.index[-1].date() for _, intra in series):
        raise ValueError("No shared latest session for the portfolio equities.")
    stamp = bars.index[-1]
    today = datetime.now(EASTERN).date()
    if not 0 <= (today - stamp.date()).days <= 6:
        raise ValueError("Yahoo's latest shared equity bar is outside the six-day freshness window.")
    session = bars.loc[bars.index.date == stamp.date()]
    daily = daily.loc[daily.index < stamp.normalize()]  # Exclude the possibly incomplete trading day.
    if len(daily) < 21:
        raise ValueError("Fewer than 21 complete common daily prices.")
    spots = bars.iloc[-1]
    positions = POSITIONS[["weight","sector","protect","strike_ratio","Provider sector"]].copy()
    positions["Close (USD)"] = spots
    payload = {key: DATA[key] for key in ("sector_response_assumptions","entry_fee_per_contract_usd",
                                           "capital_usd","cash_reserve","shock_grid")}
    payload.update(positions=positions.reset_index().to_dict("records"), valuation_date=stamp.date().isoformat(),
                   market_bar=stamp.isoformat(), covariance=daily.pct_change().dropna().cov().mul(252).to_dict(),
                   common_observations=len(daily), history_start=str(daily.index[0].date()),
                   history=pack(daily, "%Y-%m-%d"), session=pack(session, "%Y-%m-%d %H:%M"),
                   option_error="", selected_expiry=None, puts={})
    try:
        payload["selected_expiry"], payload["puts"] = option_quotes(spots, stamp.date(), today)
    except Exception as exc:
        payload["option_error"] = f"Put comparison unavailable. {str(exc)[:220]}"
    payload["fetched_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return payload


def latest_market(manual=False):
    """Coalesce dashboard polls, including failures; keep the last coherent market snapshot."""
    global _last_good, _last_attempt, _last_error
    with _lock:
        if monotonic() - _last_attempt >= (30 if manual else 290):
            try:
                _last_good = fetch_market()
                _last_error = ""
            except Exception as exc:
                _last_error = f"Yahoo refresh failed. {str(exc)[:220]}"
            _last_attempt = monotonic()
        return _last_good, _last_error
