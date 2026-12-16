"""Run the local coursework dashboard with uv run python app.py."""
from dash import Dash, Input, Output, ctx, dcc, html
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import datetime
from market_data import EASTERN, latest_market

from hedge_model import CAPITAL, DATA, GRID, POSITIONS, PUTS, RESERVE, compare

app = Dash(__name__, title="Portfolio Hedge Lab")
STYLES = {"No hedge": ("#394763", "dash", "circle"),
          "Half target": ("#945318", "dot", "diamond"),
          "Target cover": ("#006d69", "solid", "square")}


def money(value):
    return f"{'-' if value < -0.005 else ''}${abs(value):,.0f}"


def field(label, key, value, low, high, step=1):
    return html.Div([html.Label(label, htmlFor=key),
                     dcc.Input(id=key, type="number", value=value, min=low, max=high,
                               step=step, debounce=True)], className="field")


def table(headers, rows, caption):
    return html.Div(html.Table([
        html.Caption(caption), html.Thead(html.Tr([html.Th(h, scope="col") for h in headers])),
        html.Tbody([html.Tr([html.Th(row[0], scope="row"), *[html.Td(v) for v in row[1:]]])
                    for row in rows])]), className="table-wrap")


def graph(figure):
    figure.update_layout(template="plotly_white", autosize=True, font=dict(family="Arial", size=13),
                         paper_bgcolor="white", margin=dict(l=62, r=16, t=45, b=42),
                         legend=dict(orientation="h", y=1.04, yanchor="bottom", x=0), dragmode=False)
    figure.update_xaxes(fixedrange=True, automargin=True)
    figure.update_yaxes(fixedrange=True, automargin=True, gridcolor="#e6ebe9")
    return html.Div(dcc.Graph(figure=figure, responsive=True, config={"displayModeBar": False},
                              style={"height":"100%", "width":"100%"}), className="chart-box")


weights_ids = [f"weight-{s}" for s in POSITIONS.index]
cover_ids = [f"cover-{s}" for s in PUTS.index]
VIEWS = ["Decision", "Exposure", "Price history", "Holdings", "Sources"]


def view_section(label, children):
    return html.Section(children, id=f"view-{VIEWS.index(label)}",
                        hidden=label != VIEWS[0], className="view", **{"aria-label":label})


def subviews(key, labels, compact=False):
    return dcc.RadioItems(id=key, options=labels, value=labels[0], inline=True,
                          className="switch subviews" + (" compact-only" if compact else ""))


app.layout = html.Main([
    html.Header([html.H1("Portfolio Hedge Lab"), html.Div([
        dcc.RadioItems(id="mode", options=[{"label":"Historical replay", "value":"archive"},
                                           {"label":"Latest from Yahoo Finance", "value":"live"}],
                       value="archive", inline=True, className="switch"),
        html.Div(html.Button("Refresh", id="refresh", n_clicks=0), id="refresh-wrap",
                 style={"display":"none"})], className="feed-controls")]),
    html.Div([html.Span(id="stamp"), dcc.Loading(html.Span(id="feed-status", role="status"), type="dot"),
              dcc.Interval(id="poll", interval=300_000, disabled=True), dcc.Store(id="feed")],
             className="feed-line"),
    html.Section([html.H2("Client mandate"),
                  field("Reference shock (%)", "shock", -20, 100 * GRID.min(), 100 * GRID.max(), 0.5),
                  field("Loss limit at expiry ($)", "loss", 150000, 0, CAPITAL),
                  field("Entry budget ($)", "budget", min(10000, RESERVE), 0, RESERVE)],
                 className="mandate", **{"aria-label":"Client mandate"}),
    html.Nav(dcc.RadioItems(id="view", value=VIEWS[0], options=VIEWS, inline=True,
                            className="view-picker"), **{"aria-label":"Dashboard views"}),
    html.Div([
        view_section("Decision", [subviews("decision-detail", ["Checks","Payoff curve"], True), html.Div(id="results")]),
        view_section("Exposure", html.Div(id="exposure")),
        view_section("Price history", [
            html.H2("Unhedged portfolio value"),
            dcc.RadioItems(id="period", value="default", inline=True, className="switch",
                           options=[{"label":l,"value":v} for l,v in
                                    [("Mode default","default"),("1 month","1m"),("6 months","6m"),("All daily data","all")]]),
            html.Div(id="history-view")]),
        view_section("Holdings", [subviews("holding-detail", ["Allocation","Contracts"], True), html.Div([
            html.Section([html.H2("Portfolio weights"), html.P(f"{money(CAPITAL)} capital · {money(RESERVE)} cash. Set equity weights to total 100%."),
                          html.Div([field(f"{s} weight (%)", key, round(100 * POSITIONS.loc[s,"weight"],8),0,100,0.1)
                                    for s,key in zip(POSITIONS.index,weights_ids)], className="edit"),
                          html.H3("Target share coverage"),
                          html.Div([field(f"{s} covered (%)",key,100 * POSITIONS.loc[s,"protect"],0,100)
                                    for s,key in zip(PUTS.index,cover_ids)], className="edit")]),
            html.Section([html.H2("Option contracts"), html.Div(id="contracts")])
        ], className="columns")]),
        view_section("Sources", [subviews("source-detail", ["Equities","Put quotes","Method"]), html.Div(id="source")])
    ], className="workspace")
], lang="en")


@app.callback([Output(f"view-{i}", "hidden") for i in range(len(VIEWS))], Input("view","value"))
def show_view(selected):
    return [item != selected for item in VIEWS]


def source_details(data, positions, puts, selected):
    live = "market_bar" in data
    if selected == "Equities":
        return table(["Ticker", "Scenario group", "Provider sector", "5-min close" if live else "Close"],
                        [[s, r.sector, r["Provider sector"], f"${r['Close (USD)']:,.2f}"]
                         for s, r in positions.iterrows()], "Holdings and sector definitions")
    if selected == "Put quotes":
        return table(["Contract", "Basis", "Premium", "Strike", "Trade or fetch (UTC)"],
                        [[r.contractSymbol, r.get("basis", "Ask"), f"${r.get('premium', r.ask):.2f}",
                          f"${r.strike:.2f}", (r.get("trade_utc") or r.fetched_utc)[:19]]
                         for _, r in puts.iterrows()], "Selected put quotes")
    return html.Section([html.H2("Data and assumptions"),
                  html.P(f"Yahoo Finance via yfinance. Price session {data['valuation_date']}. "
                         f"Covariance uses daily adjusted-close returns over {data['common_observations']} common "
                         f"price observations from {data['history_start']} to {data['history']['dates'][-1]}. Cash earns zero."),
                  html.P("Each group’s price change equals the reference shock times its specified response. "
                         + " · ".join(f"{k} × {v:g}" for k, v in data["sector_response_assumptions"].items())),
                  html.P(f"Entry uses the ask or a same-session trade estimate plus {money(data['entry_fee_per_contract_usd'])} per contract. "
                         "Each contract covers 100 shares. On expiry the payoff per covered share is the positive "
                         "part of strike minus closing price. Future dividends, interest, taxes and exit costs are excluded.")
                  ], className="panel source")


@app.callback(Output("poll","disabled"), Output("refresh-wrap","style"), Input("mode","value"))
def toggle_feed(mode):
    return mode != "live", {} if mode == "live" else {"display":"none"}


@app.callback(Output("feed","data"), Output("feed-status","children"), Output("stamp","children"),
              Input("mode","value"), Input("poll","n_intervals"), Input("refresh","n_clicks"))
def load_feed(mode, tick, clicks):
    if mode == "archive":
        return ({"mode":mode}, "Saved equity closes and put quotes · Offline replay",
                [html.Strong(DATA["valuation_date"])])
    data, error = latest_market(manual=ctx.triggered_id == "refresh")
    if not data:
        return {"mode":mode}, error + " Retry or select Historical replay.", ["Yahoo Finance", "Unavailable"]
    warning = f"{error} Showing the last successful update. " if error else ""
    if any(p.get("basis") == "Last trade" for p in data["puts"].values()):
        warning += "Put costs estimated from last trades. "
    message = (warning + f"5-min bar {data['market_bar'][11:16]} New York · "
               f"Retrieved {data['fetched_utc'][:16].replace('T',' ')} UTC · Checks every 5 min · Quotes may be delayed")
    return {"mode":mode, "snapshot":data}, message, html.Strong(data["valuation_date"])


def active_data(mode, feed):
    if mode == "archive":
        return DATA
    return (feed or {}).get("snapshot") if (feed or {}).get("mode") == mode else None


@app.callback(Output("history-view","children"), Input("mode","value"), Input("feed","data"),
              Input("period","value"), *[Input(key,"value") for key in weights_ids])
def history_view(mode, feed, period, *weights):
    data = active_data(mode, feed)
    if not data:
        return html.P("Waiting for Yahoo prices.")
    w = np.asarray(weights, dtype=float) / 100
    if not np.isfinite(w).all() or min(w) < 0 or not np.isclose(sum(w),1,rtol=0,atol=1e-8):
        return html.P("Equity weights must be non-negative and total 100%.")
    intraday = period == "default" and mode == "live"
    source = data["session" if intraday else "history"]
    prices = pd.DataFrame(source["values"], columns=source["tickers"],
                          index=pd.to_datetime(source["dates"]))[POSITIONS.index]
    if not intraday and period != "all":
        months = 1 if period == "1m" else 6
        prices = prices.loc[prices.index > prices.index[-1] - pd.DateOffset(months=months)]
    values = RESERVE + ((prices / prices.iloc[0]) @ w) * (CAPITAL - RESERVE)
    gain = values.iloc[-1] - CAPITAL
    dates = prices.index.strftime("%H:%M" if intraday else "%Y-%m-%d")
    chart = go.Figure(go.Scatter(x=dates, y=values, name="Portfolio value", mode="lines",
                                 line=dict(color="#006d69",width=3), hovertemplate="%{x} · $%{y:,.0f}<extra></extra>"))
    chart.add_hline(y=CAPITAL, line_dash="dot", line_color="#607079")
    chart.update_xaxes(type="category", nticks=7, title="5-minute bars · New York time" if intraday else "Trading date")
    chart.update_yaxes(title="Portfolio value (USD)", tickformat="~s")
    window = f"Session {data['valuation_date']}" if intraday else f"{dates[0]} to {dates[-1]}"
    return [html.P(f"{window}. With {money(CAPITAL)} allocated at the first displayed price, "
                   f"the unhedged portfolio would finish at {money(values.iloc[-1])} "
                   f"({gain / CAPITAL:+.2%}). Weights set initial holdings; cash stays fixed."),
            graph(chart), html.P("Uses observed 5-minute prices." if intraday else
                                 "Uses observed dividend- and split-adjusted daily prices.")]


@app.callback(Output("source","children"), Input("mode","value"), Input("feed","data"), Input("source-detail","value"))
def sources(mode, feed, selected):
    data = active_data(mode, feed)
    if data:
        return source_details(data, pd.DataFrame(data["positions"]).set_index("ticker"),
                              pd.DataFrame.from_dict(data["puts"],orient="index"), selected)
    return None


@app.callback(Output("results", "children"), Output("exposure","children"), Output("contracts","children"), Input("mode","value"), Input("feed","data"),
              *[Input(key, "value") for key in ["shock", "loss", "budget", *weights_ids, *cover_ids]])
def decision(mode, feed, shock, limit, budget, *inputs):
    data = active_data(mode, feed)
    if data is None:
        message = "Waiting for a complete market snapshot."
    elif data.get("option_error"):
        message = data["option_error"]
    elif mode == "live" and data["selected_expiry"] < datetime.now(EASTERN).date().isoformat():
        message = "The cached options have expired. Refresh Yahoo quotes."
    else:
        result = update(shock, limit, budget, *inputs, data=data)
        if isinstance(result, tuple):
            return result
        return result, result, result
    notice = html.P(message, role="status", className="error")
    return notice, notice, notice


def limit_cell(value, room, passed):
    if abs(room) < 0.000001:
        label = "At limit"
    else:
        label = f"{money(abs(room))} {'left' if passed else 'over'}"
    return html.Div([html.Strong(money(value)), html.Small(label)],
                    className="measure within" if passed else "measure breach")


def update(shock, limit, budget, *inputs, data=DATA):
    split = len(weights_ids)
    expiry = data["selected_expiry"]
    try:
        rows, paths, details, risk = compare(inputs[:split], inputs[split:], shock, limit, budget, snapshot=data)
    except ValueError as error:
        return html.P(str(error), role="alert", className="error")
    passing = [row for row in rows if row["status"] == "Meets both limits"]
    winner = min(passing, key=lambda row: row["cost"]) if passing else None
    title = f"{winner['name']} meets both limits" if winner else "No tested strategy meets both limits"
    baseline = rows[0]
    if winner is baseline:
        note = (f"Holding the shares gives {money(baseline['pnl'])} at expiry in this stress, "
                f"within the loss limit by {money(baseline['margin'])}. The entry cost is $0.")
    elif winner:
        gain = winner["pnl"] - baseline["pnl"]
        note = (f"Put payout {money(gain + winner['cost'])} less entry cost {money(winner['cost'])} improves P&L by {money(gain)}. "
                f"This is the cheapest qualifying choice; {money(winner['margin'])} remains to the loss limit.")
    else:
        best = max((r for r in rows if r["name"] in paths), key=lambda r:r["pnl"])
        note = (f"The best outcome within the entry budget is {best['name']} at {money(best['pnl'])}, "
                f"short of the loss limit by {money(-best['margin'])}.")
        over = [r for r in rows if r["status"] == "Over budget" and r["margin"] >= 0]
        if over:
            near = min(over,key=lambda r:r["cost"])
            note += f" {near['name']} would meet the loss limit and requires {money(near['cost'] - budget)} more budget."
    chart = go.Figure()
    for row in rows:
        name = row["name"]
        if name not in paths:
            continue
        color, dash, symbol = STYLES[name]
        chart.add_scatter(x=100 * GRID, y=paths[name], name=name, line=dict(color=color, dash=dash, width=3),
                          hovertemplate="%{x:.1f}% · $%{y:,.0f}<extra>%{fullData.name}</extra>")
        chart.add_scatter(x=[shock], y=[row["pnl"]], name=name, mode="markers",
                          marker=dict(color=color, symbol=symbol, size=10), showlegend=False,
                          hovertemplate="%{x:.1f}% · $%{y:,.0f}<extra>%{fullData.name}</extra>")
    chart.add_hline(y=-limit, line_color="#805067", line_dash="dashdot",
                    annotation_text=f"Loss limit {money(-limit)}", annotation_position="bottom right")
    chart.add_vline(x=shock, line_color="#868f90", line_width=1, layer="below")
    chart.update_xaxes(title_text="Assumed reference shock (%)", ticksuffix="%")
    chart.update_yaxes(title_text="Portfolio P&L (USD)", tickformat="~s", zerolinecolor="#586166")
    chart.update_xaxes(range=[100 * GRID.min() - 1, 100 * GRID.max() + 1])
    chart.update_yaxes(range=[min(-0.55 * CAPITAL, -limit * 1.1, min(min(v) for v in paths.values()) * 1.1),
                              max(0.42 * CAPITAL, max(max(v) for v in paths.values()) * 1.1)])
    largest = risk.Volatility.idxmax()
    risk = risk.reindex(list(dict.fromkeys(POSITIONS.sector))[::-1])
    bars = go.Figure()
    for column, label, color, pattern in [
        ("Capital", "Share of capital", "#606e82", ""),
        ("Volatility", "Share of volatility", "#006d69", "/")
    ]:
        bars.add_bar(x=risk[column], y=risk.index, name=label, orientation="h",
                     marker=dict(color=color, pattern_shape=pattern), texttemplate="%{x:.1f}%",
                     textposition="outside", cliponaxis=False)
    bars.update_layout(barmode="group")
    bars.update_xaxes(title_text="Share (%)", ticksuffix="%", range=[min(0, risk.min().min() * 1.3), max(100, risk.max().max() * 1.25)])
    cells = []
    for row in rows:
        eligible = row["status"] == "Meets both limits"
        if row["status"] == "Zero contracts":
            verdict = "No contracts"
        elif row is winner:
            verdict = "Selected"
        else:
            verdict = "Eligible" if eligible else "Outside limits"
        strategy = html.Div([html.Strong(row["name"]), html.Small(verdict)],
                            className="strategy chosen" if row is winner else "strategy")
        cells.append([strategy, limit_cell(row["cost"], budget-row["cost"], row["cost"] <= budget),
                      limit_cell(row["pnl"], row["margin"], row["margin"] >= -1e-6)])
    matrix = html.Section([html.H2("Mandate checks"),
                           table(["Strategy", "Entry cost", "Expiry P&L"], cells,
                                 f"Budget {money(budget)} · Loss limit {money(limit)}"),
                           html.P("Half target halves each coverage request before rounding to whole contracts.",
                                  className="footnote")], className="panel matrix")
    stress = html.Section([html.H2("Expiry P&L across shocks"),
                           graph(chart), html.P("Markers show the chosen shock. Curves include fundable choices.",
                                                className="footnote")], className="panel")
    overview = html.Div([
        html.Section([html.Div(f"Stress {shock:g}%  ·  Expiry {expiry}", className="kicker"),
                      html.H2(title), html.P(note)], className="decision" if winner else "decision exception",
                     role="status"), html.Div([matrix,stress], className="columns decision-grid")])
    risk_view = html.Div([
        html.H2("Sources of portfolio volatility"),
        html.P(f"{largest} contributes {risk.loc[largest,'Volatility']:.1f}% of historical volatility "
               f"at these weights and {risk.loc[largest,'Capital']:.1f}% of capital."),
        html.Div([graph(bars), table(["Scenario group","Capital","Volatility"],
                                    [[s,f"{r.Capital:.2f}%",f"{r.Volatility:.2f}%"] for s,r in risk.iterrows()],
                                    "Capital and volatility shares")], className="columns"),
        html.P("Group labels follow the scenario configuration. " +
               " ".join(f"{s} is grouped with {r.sector}; its provider sector is {r['Provider sector']}."
                        for s,r in POSITIONS.iterrows() if r.sector != r["Provider sector"]))])
    contracts = table(["Protection","Ticker","Contracts","Coverage","Strike"],
                      [[n,s,c,f"{pct:.1f}%",money(k)] for n,s,c,pct,k in details],
                      "Required contracts, including over-budget proposals.")
    return overview, risk_view, contracts


if __name__ == "__main__":
    import sys
    if "--open" in sys.argv:
        import webbrowser
        from werkzeug.serving import make_server
        server = make_server("127.0.0.1", 8050, app.server, threaded=True)
        webbrowser.open("http://127.0.0.1:8050/")
        server.serve_forever()
    else:
        app.run(host="127.0.0.1", port=8050, debug=False)
