import {compare, exposure} from "./model.mjs?v=2";

const el = id => document.getElementById(id);
const usd = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", maximumFractionDigits: 0});
const money = v => usd.format(Math.abs(v) < 0.000001 ? 0 : v);
const percent = v => `${v.toFixed(1)}%`;
const price = v => "$" + v.toFixed(2);
const value = id => el(id).valueAsNumber;
let data, archive, latest;
let view = "decision";
let fetching = false;

function table(id, headings, rows) {
  const table = document.createElement("table");
  const header = table.createTHead().insertRow();
  for (const heading of headings) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = heading;
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((v, index) => {
      const cell = document.createElement(index ? "td" : "th");
      if (!index) cell.scope = "row";
      if (typeof v === "object") {
        const small = document.createElement("small");
        small.textContent = v.detail;
        cell.append(v.text, small);
        cell.className = v.style;
      } else cell.textContent = v;
      tr.append(cell);
    });
  }
  el(id).replaceChildren(table);
}

function measure(n, gap) {
  const over = gap < -1e-6;
  return {text: money(n), style: over ? "over" : "",
    detail: Math.abs(gap) < 1e-6 ? "At limit" : `${money(Math.abs(gap))} ${over ? "over" : "left"}`};
}

function plot(id, traces, layout) {
  if (!window.Plotly) {
    el(id).textContent = "The chart library could not load. Check the connection and reload.";
    return;
  }
  Plotly.react(el(id), traces, {
    font: {family: "Arial", color: "#284249", size: 12},
    margin: {l: 63, r: 24, t: 45, b: 48},
    legend: {orientation: "h", y: 1.04, yanchor: "bottom", itemclick: false, itemdoubleclick: false},
    dragmode: false, ...layout
  }, {displayModeBar: false, responsive: true});
}

function showDecision(rows, shock, limit, budget) {
  const winner = rows.find(row => row.eligible);
  const title = winner ? `${winner.name} meets both limits` : "No tested strategy meets both limits";
  let note;
  if (winner === rows[0]) {
    note = `Holding alone gives ${money(winner.pnl)} at expiry and costs $0 to enter.`;
  } else if (winner) {
    const gain = winner.pnl - rows[0].pnl;
    note = `Put payout ${money(gain + winner.cost)} less entry cost ${money(winner.cost)} improves P&L by ${money(gain)}. This is the cheapest qualifying choice.`;
  } else {
    const best = rows.filter(r => r.funded).reduce((a,b) => a.pnl >= b.pnl ? a : b);
    note = `${best.name} gives the best funded outcome and exceeds the loss limit by ${money(-limit - best.pnl)}.`;
    const near = rows.find(r => r.cost > budget && r.pnl + limit >= -1e-6);
    if (near) note += near.cost > data.capital_usd * data.cash_reserve
      ? ` ${near.name} exceeds the cash reserve.`
      : ` ${near.name} needs ${money(near.cost - budget)} more budget to qualify.`;
  }
  el("summary").hidden = false;
  el("summary").classList.toggle("exception", !winner);
  el("summary").querySelector("h2").textContent = title;
  el("summary").querySelector("p").textContent = note;
  table("checks", ["Strategy", "Entry cost", "Expiry P&L"], rows.map(r => {
    let detail = r.eligible ? "Eligible" : "Outside limits";
    if (r.empty) detail = "No contracts";
    if (r === winner) detail = "Selected";
    return [{text:r.name, detail, style:r === winner ? "selected" : ""},
      measure(r.cost, budget - r.cost), measure(r.pnl, limit + r.pnl)];
  }));
  const traces = [];
  const styles = [["#394763","dash","circle"],["#945318","dot","diamond"],["#006d69","solid","square"]];
  rows.forEach((r, i) => {
    if (!r.funded) return;
    const [color, dash, symbol] = styles[i];
    const label = {name:r.name, hovertemplate:"%{x:.1f}% · $%{y:,.0f}<extra>%{fullData.name}</extra>"};
    traces.push({...label, x:data.shock_grid.map(x => x*100), y:r.path, mode:"lines", line:{color,dash,width:3}});
    traces.push({...label, x:[shock], y:[r.pnl], mode:"markers", showlegend:false, marker:{color,symbol,size:10}});
  });
  plot("curve", traces, {
    xaxis:{title:{text:"Reference shock (%)"},ticksuffix:"%",range:[-41,31],fixedrange:true},
    yaxis:{title:{text:"Profit / loss (USD)"},tickformat:"~s",fixedrange:true,
      range:[Math.min(-data.capital_usd * .55, -limit * 1.12),data.capital_usd * .42]},
    shapes:[
      {type:"line",xref:"paper",x0:0,x1:1,y0:-limit,y1:-limit,line:{color:"#805067",dash:"dashdot"}},
      {type:"line",yref:"paper",y0:0,y1:1,x0:shock,x1:shock,line:{color:"#778783",width:1},layer:"below"}
    ],
    annotations:[{text:`Loss limit ${money(-limit)}`,xref:"paper",x:1,y:-limit,yanchor:"top",showarrow:false}]
  });
}

function showHistory(weights) {
  const period = el("period").value;
  const intraday = period === "session";
  const history = intraday ? data.session : data.history;
  el("history-note").textContent = `Buy and hold from the first price shown with fixed cash. Uses ${intraday ? "5-minute closing prices" : "adjusted daily closes"}. No options are included.`;
  const cutoff = new Date(history.dates.at(-1).slice(0,10));
  if (!intraday && period !== "all") cutoff.setUTCMonth(cutoff.getUTCMonth() - Number(period));
  const start = intraday || period === "all" ? 0 : history.dates.findIndex(d => d > cutoff.toISOString().slice(0,10));
  const dates = history.dates.slice(start);
  const fractions = history.tickers.map(ticker => weights[data.positions.findIndex(p => p.ticker === ticker)] / 100);
  const values = history.values.slice(start).map(row => {
    const relative = row.reduce((total, price, i) => total + fractions[i] * price / history.values[start][i], 0);
    return data.capital_usd * (data.cash_reserve + relative * (1 - data.cash_reserve));
  });
  el("performance").textContent = `${dates[0]} to ${dates.at(-1)} · ${money(data.capital_usd)} to ${money(values.at(-1))} (${percent(100*(values.at(-1)/data.capital_usd-1))})`;
  plot("prices", [{x:dates, y:values, mode:values.length === 1 ? "markers" : "lines", line:{color:"#006d69",width:3},
    hovertemplate:"%{x} · $%{y:,.0f}<extra></extra>"}], {
    xaxis:{tickformat:intraday ? "%H:%M" : period === "1" ? "%d %b" : "%b %Y",nticks:6,title:{text:intraday ? "New York time" : "Trading date"}},
    yaxis:{tickformat:"~s",title:{text:"Portfolio value (USD)"}}
  });
}

function showExposure(weights) {
  const groups = exposure(data,weights);
  table("groups",["Scenario group","Capital","Volatility"],groups.map(g=>[g.name,percent(g.capital),percent(g.risk)]));
  plot("risk", ["capital","risk"].map((key,i) => ({
    type:"bar", orientation:"h", name:i ? "Volatility share" : "Capital share",
    y:groups.map(g=>g.name), x:groups.map(g=>g[key]),
    marker:{color:i ? "#006d69" : "#606e82",pattern:{shape:i ? "/" : ""}},
    texttemplate:"%{x:.1f}%", textposition:"auto"
  })),{barmode:"group",yaxis:{automargin:true,autorange:"reversed"},xaxis:{ticksuffix:"%"}});
}

function showSources(rows, shock) {
  table("equities",["Ticker","Group","Price","Response","At expiry"],data.positions.map(p => {
    const response = data.sector_response_assumptions[p.sector];
    return [p.ticker,p.sector,price(p["Close (USD)"]),`×${response}`,price(p["Close (USD)"] * (1 + shock / 100 * response))];
  }));
  table("quotes",["Contract","Strike","Premium","Basis"],Object.values(data.puts).map(p=>[
    p.contractSymbol,price(p.strike),price(p.premium ?? p.ask),
    p.trade_utc ? `Trade ${p.trade_utc.slice(11,16)} UTC` : "Ask"]));
  el("observations").textContent = `${data.common_observations} daily adjusted prices per holding from ${data.history_start} through ${data.history.dates.at(-1)}. Each stock moves by ${shock}% times its group response.`;
  el("method").textContent = `Each contract costs 100 times the premium plus ${money(data.entry_fee_per_contract_usd)}. Where the ask is missing, a same-session trade estimates the premium. Execution prices may differ.`;
  const target = rows[2];
  const payout = target.legs.reduce((sum,leg)=>sum + leg.payout(shock/100),0);
  el("breakdown").textContent = `Target cover at expiry. Stocks ${money(rows[0].pnl)} + put payout ${money(payout)} - entry cost ${money(target.cost)} = ${money(target.pnl)} (rounded).`;
}

function render() {
  const current = el(view);
  document.querySelectorAll("main > section").forEach(s => s.hidden = s !== current);
  el("error").hidden = true;
  if (!data) {
    current.hidden = true;
    return;
  }
  const weights = data.positions.map(p => value("weight-" + p.ticker));
  const coverage = Object.fromEntries(Object.keys(data.puts).map(t => [t,value("cover-" + t)]));
  const shock = value("shock"), limit = value("loss"), budget = value("budget");
  const total = weights.reduce((sum,w)=>sum+w,0);
  el("capital").textContent = `${money(data.capital_usd)} total · ${money(data.capital_usd * data.cash_reserve)} cash · Weights ${percent(total)} of 100%`;
  if (!el("mandate").checkValidity() || Math.abs(total - 100) > 1e-7) {
    el("error").textContent = "Check your inputs. Equity weights must total 100%, coverage must be 0–100%, and entry budget cannot exceed the cash reserve.";
    el("error").hidden = false;
    el("contracts").replaceChildren();
    current.hidden = view !== "holdings";
    return;
  }
  if (view === "history") return showHistory(weights);
  if (view === "exposure") return showExposure(weights);
  const expired = data === latest && data.selected_expiry < new Date().toLocaleDateString("sv-SE",{timeZone:"America/New_York"});
  if (data.option_error || expired) {
    el("error").textContent = data.option_error || "Saved puts have expired. Check for updated quotes.";
    el("error").hidden = false;
    el("contracts").replaceChildren();
    current.hidden = view !== "holdings";
    return;
  }
  const rows = compare(data,weights,coverage,shock,limit,budget);
  if (view === "sources") return showSources(rows,shock);
  if (view === "holdings") {
    table("contracts",["Proposal","Ticker","Count","Covered","Strike"],rows.slice(1).flatMap(
      r=>r.legs.map(l=>[r.name,l.ticker,l.count,percent(l.covered),price(l.strike)])));
  } else showDecision(rows,shock,limit,budget);
}

function input(container, id, label, initial) {
  const field = document.createElement("label");
  field.textContent = label;
  const control = document.createElement("input");
  Object.assign(control,{type:"number",min:0,max:100,step:"any",required:true,id,defaultValue:initial});
  control.setAttribute("form","mandate");
  field.append(control);
  el(container).append(field);
}

async function readFile(file) {
  const response = await fetch("./data/" + file + ".json", {cache:"no-store"});
  if (!response.ok) throw new Error("Missing snapshot");
  return response.json();
}

function displaySnapshot() {
  const live = el("mode").value === "latest";
  data = live ? latest : archive;
  el("session").disabled = !live;
  el("refresh").hidden = !live;
  if (data) {
    const stamp = live ? `Yahoo · ${data.market_bar.slice(0,16).replace("T"," ")} New York · Fetched ${data.fetched_utc.slice(0,16).replace("T"," ")} UTC`
                       : `Historical replay · ${data.valuation_date}`;
    el("snapshot").textContent = stamp + (data.selected_expiry ? ` · Expiry ${data.selected_expiry}` : " · Equities only");
    if (Object.values(data.puts).some(p=>p.basis === "Last trade")) el("snapshot").textContent += " · Put costs estimated from last trades";
    if (live && Date.now() - Date.parse(data.fetched_utc) > 3600000) el("snapshot").textContent += " · Saved quotes over 1 hour old";
  } else el("snapshot").textContent = "Loading Yahoo snapshot…";
  render();
}

async function refresh() {
  if (fetching) return;
  fetching = true;
  el("refresh").disabled = true;
  try {
    const next = await readFile("latest");
    if (!next.option_error && !Object.keys(archive.puts).every(t=>next.puts[t]?.premium > 0)) throw new Error("Missing premium");
    latest = next;
    if (el("mode").value === "latest") displaySnapshot();
  } catch {
    if (el("mode").value === "latest") el("snapshot").textContent = latest
      ? `Update failed · Saved prices from ${latest.valuation_date} · See Data & method for premium sources`
      : "Yahoo snapshot unavailable. Choose Historical replay or retry.";
  } finally {
    fetching = false;
    el("refresh").disabled = false;
  }
}

async function start() {
  archive = await readFile("decision_snapshot");
  el("shock").min = 100 * archive.shock_grid[0];
  el("shock").max = 100 * archive.shock_grid.at(-1);
  el("loss").max = archive.capital_usd;
  el("budget").max = archive.capital_usd * archive.cash_reserve;
  for (const p of archive.positions) {
    input("weights","weight-" + p.ticker,p.ticker + " (%)",100*p.weight);
    if (archive.puts[p.ticker]) input("coverage","cover-" + p.ticker,p.ticker + " (%)",100*p.protect);
  }
  for (const button of document.querySelectorAll("nav button")) {
    button.onclick = () => {
      view = button.dataset.view;
      document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-pressed",b === button));
      render();
    };
  }
  el("mandate").onsubmit = event => event.preventDefault();
  // The browser restores default values after dispatching the reset event.
  el("mandate").onreset = () => requestAnimationFrame(render);
  document.querySelectorAll("input").forEach(control=>control.oninput=render);
  el("period").onchange = render;
  el("mode").onchange = () => {
    const live = el("mode").value === "latest";
    el("period").value = live ? "session" : "6";
    displaySnapshot();
    if (live) refresh();
  };
  el("refresh").onclick = refresh;
  setInterval(()=>{ if (el("mode").value === "latest" && !document.hidden) refresh(); },300000);
  displaySnapshot();
}

start().catch(error => {
  console.error(error);
  el("snapshot").textContent = "Unable to load the dashboard. Reload to try again.";
});
