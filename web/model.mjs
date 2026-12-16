// Browser equivalent of the expiry accounting in hedge_model.py.
export function compare(data, weights, coverage, shock, limit, budget) {
  const invested = data.capital_usd * (1 - data.cash_reserve);
  const positions = data.positions.map((p, index) => {
    const value = invested * weights[index] / 100;
    return {
      ...p, value, shares: value / p["Close (USD)"],
      response: data.sector_response_assumptions[p.sector]
    };
  });

  const baseChange = positions.reduce((sum, p) => sum + p.value * p.response, 0);
  const levels = [["No hedge", 0], ["Half target", 0.5], ["Target cover", 1]];
  return levels.map(([name, scale]) => {
    const legs = positions.filter(p => data.puts[p.ticker]).map(p => {
      const put = data.puts[p.ticker];
      const count = Math.floor(p.shares * (coverage[p.ticker] / 100) * scale / 100);
      return {
        ticker: p.ticker, count, strike: put.strike,
        covered: p.shares ? count * 10000 / p.shares : 0,
        cost: count * ((put.premium ?? put.ask) * 100 + data.entry_fee_per_contract_usd),
        payout: move => count * 100 * Math.max(0, put.strike - p["Close (USD)"] * (1 + p.response * move))
      };
    });
    const cost = legs.reduce((total, leg) => total + leg.cost, 0);
    const result = move => baseChange * move + legs.reduce((sum, leg) => sum + leg.payout(move), 0) - cost;
    const pnl = result(shock / 100);
    const empty = scale > 0 && !legs.some(leg => leg.count);
    const funded = !empty && cost <= budget;
    const eligible = funded && pnl + limit >= -1e-6;
    return {name, cost, legs, pnl, empty, funded, eligible, path: data.shock_grid.map(result)};
  });
}

export function exposure(data, weights) {
  const contributions = data.positions.map((p, i) => weights[i] * data.positions.reduce(
    (total, q, j) => total + weights[j] * data.covariance[p.ticker][q.ticker], 0));
  const variance = contributions.reduce((a, b) => a + b, 0);
  const groups = new Map();
  data.positions.forEach((p, i) => {
    if (!groups.has(p.sector)) groups.set(p.sector, {name: p.sector, capital: 0, risk: 0});
    const group = groups.get(p.sector);
    group.capital += weights[i] * (1 - data.cash_reserve);
    group.risk += 100 * contributions[i] / variance;
  });
  return [...groups.values()];
}
