import {compare, exposure} from "./model.mjs?v=2";

const el = id => document.getElementById(id);
const usd = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", maximumFractionDigits: 0});
const money = v => usd.format(Math.abs(v) < 0.000001 ? 0 : v);
const percent = v => `${Number(v.toFixed(9)).toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:1})}%`;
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

const params = new URLSearchParams(location.search);
const text = (id, s) => el(id).textContent = s;
const putSymbols = () => Object.keys(archive.puts);
let weights, coverage, across = params.get("chart") === "curve";
let chartValues, currentRows;

function summary(title,note="",warn=false) {
  text("headline",title);
  text("note",note);
  el("headline").classList.toggle("warn",warn);
}

function plot(id,traces,layout,description) {
  const box = el(id);
  box.setAttribute("aria-label",description);
  if (!window.Plotly) {
    box.textContent = "Chart unavailable. Open Data & method for the values.";
    return;
  }
  const compact = box.clientWidth < 590;
  const axis = {fixedrange:true,nticks:compact?4:7,gridcolor:"#d5dfe6",zerolinecolor:"#677b8c"};
  Plotly.react(box,traces,{
    font:{family:"Arial",size:compact?14:16,color:"#344b60"},
    margin:{l:compact?70:90,r:34,t:layout.showlegend?56:22,b:id==="curve"?60:42},
    legend:{orientation:"h",y:1.04,yanchor:"bottom",itemclick:false,itemdoubleclick:false},
    hovermode:false,dragmode:false,...layout,
    xaxis:{...axis,...layout.xaxis},yaxis:{...axis,...layout.yaxis}
  },{responsive:true,displayModeBar:false});
}

function showCurve(rows,shock,limit) {
  const lines = [];
  const styles = [["#455975","dash","circle"],["#985019","dot","diamond"],["#006d60","solid","square"]];
  rows.forEach((r,i)=>{
    if (r.empty) return;
    const [color,dash,symbol] = styles[i];
    lines.push({name:r.name,x:data.shock_grid.map(x=>100*x),y:r.path,mode:"lines",line:{color,dash,width:3}});
    lines.push({x:[shock],y:[r.pnl],mode:"markers",showlegend:false,marker:{color,symbol,size:10}});
  });
  const maxLoss = Math.max(100000,limit,...rows.flatMap(r=>r.path.map(v=>-v)));
  plot("curve",lines,{
    showlegend:true,xaxis:{title:{text:"Market shock"},ticksuffix:"%",range:[-41,31]},
    yaxis:{tickformat:"~s",tickprefix:"$",range:[-maxLoss*1.14,Math.max(...rows.flatMap(r=>r.path))*1.12]},
    shapes:[{type:"line",xref:"paper",x0:0,x1:1,y0:-limit,y1:-limit,line:{color:"#903e0e",dash:"dashdot"}},
            {type:"line",yref:"paper",y0:0,y1:1,x0:shock,x1:shock,line:{color:"#687887",width:1.5},layer:"below"}],
    annotations:[{text:"Limit "+money(-limit),xref:"paper",x:1,y:-limit,yanchor:"bottom",bgcolor:"white",showarrow:false}]
  },"Profit and loss by market shock, including over-budget scenarios. Chart values are available in Data & method.");
}

// Keep the zero origin and the threshold on the same scale for every proposal.
function comparison(rows,limit,budget,winner) {
  const losses = rows.every(r=>r.pnl<=0);
  text("outcome",losses?"Loss at expiry":"Profit or loss at expiry");
  const values = rows.map(r=>losses ? -r.pnl : r.pnl);
  const marker = losses ? limit : -limit;
  const lo = Math.min(0,marker,...values), hi = Math.ceil(Math.max(0,marker,...values)/50000)*50000;
  const x = n => 100*(n-lo)/(hi-lo||1);
  const chart = el("comparison");
  chart.style.setProperty("--limit",x(marker)+"%");
  chart.innerHTML = '<div class="bar-row headings"><span>Strategy</span><div class="track"><span class="threshold"></span></div><span>Entry cost</span></div>';
  const flag = chart.querySelector(".threshold");
  flag.textContent = "Limit " + money(marker);
  flag.style.transform = "translateX(-"+x(marker)+"%)";
  rows.forEach((r,i)=>{
    const row = document.createElement("div");
    row.className = "bar-row" + (r===winner?" chosen":"");
    const a = x(values[i]), b = x(0);
    row.innerHTML = '<div class="strategy"></div><div class="track" aria-hidden="true"><div class="bar"></div></div><strong class="amount"></strong><span class="cost"></span>';
    row.querySelector(".strategy").textContent = r.name;
    const bar = row.querySelector(".bar");
    bar.style.left = Math.min(a,b)+"%";
    bar.style.width = Math.abs(b-a)+"%";
    row.querySelector(".amount").textContent = r.empty?"–":money(values[i]);
    row.setAttribute("role","group");
    row.setAttribute("aria-label",r.name+(r.empty?"":", "+(losses?"loss ":"profit or loss ")+money(values[i])+", entry cost "+money(r.cost)));
    if (r.empty) bar.hidden=true;
    const cost = row.querySelector(".cost");
    cost.textContent = money(r.cost);
    const status = r.empty ? "No contracts" : r.cost>budget ? "Over budget" : r===winner ? "Selected" : r.eligible ? "Within limits" : "Over limit";
    const tag = document.createElement("span");
    tag.className = "status";
    tag.textContent = status;
    row.querySelector(".strategy").append(tag);
    if (r.cost>budget) cost.classList.add("warn");
    chart.append(row);
  });
}

function showDecision(rows,shock,limit,budget) {
  const winner = rows.find(r=>r.eligible);
  const best = rows.filter(r=>r.funded).reduce((a,b)=>a.pnl>=b.pnl?a:b);
  const near = rows.find(r=>!r.empty && r.cost>budget && r.pnl+limit>=-1e-6);
  if (winner===rows[0]) {
    summary("No hedge is needed at this shock", "Holding the shares gives "+money(winner.pnl)+" at expiry with no entry cost.");
  } else if (winner) {
    summary(winner.name+" meets both limits", "At "+shock+"%, protection reduces the loss by "+money(winner.pnl-rows[0].pnl)+" after costs.");
  } else {
    const why = near ? near.name+" exceeds the "+(near.cost>data.capital_usd*data.cash_reserve?"cash reserve.":"budget by "+money(near.cost-budget)+".")
      : best.name+" gives the smallest loss within budget, "+money(-limit-best.pnl)+" above the limit.";
    summary("No strategy meets both limits",why,true);
  }
  el("selected").setAttribute("aria-pressed",!across);
  el("all").setAttribute("aria-pressed",across);
  el("curve").hidden=!across;
  el("comparison").hidden=across;
  if (across) {
    text("outcome","Expiry P&L before budget checks");
    showCurve(rows,shock,limit);
  } else comparison(rows,limit,budget,winner);
  chartValues=()=>table("values",["Shock",...rows.map(r=>r.name)],data.shock_grid.map((x,i)=>[percent(100*x),...rows.map(r=>r.empty?"–":money(r.path[i]))]));
}

function showHistory(weights) {
  const period = el("period").value;
  const intraday = period === "session";
  const history = intraday ? data.session : data.history;
  const cutoff = new Date(history.dates.at(-1).slice(0,10));
  if (!intraday && period !== "all") cutoff.setUTCMonth(cutoff.getUTCMonth() - Number(period));
  const start = intraday || period === "all" ? 0 : history.dates.findIndex(d => d > cutoff.toISOString().slice(0,10));
  const dates = history.dates.slice(start);
  const fractions = history.tickers.map(ticker => weights[data.positions.findIndex(p => p.ticker === ticker)] / 100);
  const values = history.values.slice(start).map(row => {
    const relative = row.reduce((total, price, i) => total + fractions[i] * price / history.values[start][i], 0);
    return data.capital_usd * (data.cash_reserve + relative * (1 - data.cash_reserve));
  });
  const result = 100*(values.at(-1)/values[0]-1);
  const title = Math.abs(result)<0.05 ? "Unhedged portfolio was nearly flat" : "Unhedged portfolio "+(result<0?"lost ":"gained ")+percent(Math.abs(result));
  const note = money(values[0])+" to "+money(values.at(-1))+" · "+dates[0]+" to "+dates.at(-1)+(intraday?" ET":"");
  summary(title,note);
  plot("prices",[{x:dates,y:values,mode:values.length===1?"markers":"lines",line:{color:"#006d60",width:3}},
    {x:[dates.at(-1)],y:[values.at(-1)],mode:"markers",marker:{size:11,color:"#006d60"}}],
    {showlegend:false,xaxis:{tickformat:intraday?"%H:%M":period==="1"?"%d %b":"%b %Y",showgrid:false},
      yaxis:{tickformat:"$,.0f"},shapes:[{type:"line",xref:"paper",x0:0,x1:1,y0:values[0],y1:values[0],line:{dash:"dot",color:"#455975"}}]},
    title+". "+note+". The dotted line marks starting capital.");
  chartValues=()=>table("values",[intraday?"New York time":"Date","Portfolio"],dates.map((d,i)=>[d,money(values[i])]));
}

function showExposure(weights) {
  const groups = exposure(data,weights);
  const leader = groups.reduce((a,b)=>a.risk>b.risk?a:b);
  summary(leader.name+" drives "+percent(leader.risk)+" of volatility",
    "It holds "+percent(leader.capital)+" of total capital. Cash accounts for "+percent(100*data.cash_reserve)+".");
  const min = Math.min(0,...groups.map(g=>g.risk)), max = Math.max(100,...groups.map(g=>g.risk));
  const container = el("groups");
  container.replaceChildren();
  groups.forEach(g=>{
    const row = document.createElement("div");
    row.className="group";
    const name = document.createElement("strong");
    name.textContent=g.name;
    row.append(name);
    for (const [label,v] of [["Capital",g.capital],["Volatility",g.risk]]) {
      const pair=document.createElement("div");
      pair.innerHTML='<span></span><div class="rail" aria-hidden="true"><div class="bar"></div></div><b></b>';
      pair.querySelector("span").textContent=label;
      pair.querySelector("b").textContent=percent(v);
      const bar=pair.querySelector(".bar");
      bar.style.left=(Math.min(0,v)-min)/(max-min)*100+"%";
      bar.style.width=Math.abs(v)/(max-min)*100+"%";
      row.append(pair);
    }
    container.append(row);
  });
  chartValues=()=>table("values",["Group","Capital","Volatility"],groups.map(g=>[g.name,percent(g.capital),percent(g.risk)]));
}

function showSources() {
  const rows=currentRows,shock=value("shock");
  text("source","Yahoo Finance via yfinance · "+data.valuation_date+(data.fetched_utc?" · Retrieved "+data.fetched_utc.slice(0,16).replace("T"," ")+" UTC":""));
  text("observations","Historical volatility uses "+(data.common_observations-1)+" daily returns at the chosen weights. History follows unhedged buy and hold using adjusted daily closes or five-minute session prices.");
  chartValues();
  el("puts").hidden=el("math").hidden=!rows;
  table("equities",["Ticker","Group","Price","Response","At expiry"],data.positions.map(p=>{
    const response=data.sector_response_assumptions[p.sector];
    return [p.ticker,p.sector,price(p["Close (USD)"]),"×"+response,rows?price(p["Close (USD)"]*(1+shock/100*response)):"–"];
  }));
  if (!rows) return;
  table("quotes",["Contract","Strike","Premium","Basis"],Object.values(data.puts).map(p=>[
    p.contractSymbol,price(p.strike),price(p.premium ?? p.ask),
    p.trade_utc ? `Trade ${p.trade_utc.slice(11,16)} UTC` : "Ask"]));
  el("method").textContent = `Each contract costs 100 times the premium plus ${money(data.entry_fee_per_contract_usd)}. Where the ask is missing, a same-session trade estimates the premium. Execution prices may differ.`;
  table("contracts",["Proposal","Ticker","Count","Covered","Strike"],rows.slice(1).flatMap(
    r=>r.legs.map(l=>[r.name,l.ticker,l.count,percent(l.covered),price(l.strike)])));
  table("breakdown",["At "+shock+"%","Stocks","Payout","Cost","Net P&L"],rows.map(r=>[
    r.name,money(rows[0].pnl),money(r.pnl-rows[0].pnl+r.cost),money(r.cost),money(r.pnl)]));
}

function render() {
  document.querySelectorAll("main section").forEach(s=>s.hidden=!data||s.id!==view);
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  el("edit").disabled=el("info").disabled=!data;
  if (!data) return summary("Loading Yahoo snapshot...");
  const shock=value("shock"),limit=value("loss"),budget=value("budget");
  const expired=data===latest && data.selected_expiry<new Date().toLocaleDateString("sv-SE",{timeZone:"America/New_York"});
  const valid=el("mandate").checkValidity();
  const unavailable=data.option_error || expired || !valid;
  currentRows=unavailable?null:compare(data,weights,coverage,shock,limit,budget);
  if (view==="history") showHistory(weights);
  if (view==="exposure") showExposure(weights);
  if (view==="decision") {
    if (unavailable) {
      el("comparison").hidden=el("curve").hidden=true;
      el("info").disabled=true;
      text("outcome","Check scenario inputs");
      summary("Comparison unavailable",data.option_error||(expired?"Saved options have expired.":"Use a shock from -40% to 30%, a loss limit up to $1m and a budget up to $30,000."),true);
    } else showDecision(currentRows,shock,limit,budget);
  }
  if (el("details").open && !el("info").disabled) showSources();
}

function input(container,id,label,initial) {
  const field = document.createElement("label");
  field.textContent = label;
  const control = document.createElement("input");
  Object.assign(control,{type:"number",min:0,max:100,step:"any",required:true,id,defaultValue:initial});
  field.append(control);
  el(container).append(field);
}

async function readFile(file) {
  const response = await fetch("./data/" + file + ".json", {cache:"no-store"});
  if (!response.ok) throw new Error("Missing snapshot");
  return response.json();
}

function displaySnapshot() {
  const live=el("mode").value==="latest";
  data=live?latest:archive;
  el("session").disabled=!live;
  el("refresh").hidden=!live;
  if (data) {
    let label=live?"Yahoo · "+data.market_bar.slice(0,16).replace("T"," ")+" ET":"Replay · "+data.valuation_date;
    if (view==="decision" && data.selected_expiry) label+=" · Expiry "+data.selected_expiry;
    if (view==="decision" && Object.values(data.puts).some(p=>p.basis==="Last trade")) label+=" · Last-trade estimates";
    if (live && Date.now()-Date.parse(data.fetched_utc)>3600000) label+=" · Saved over 1h ago";
    text("snapshot",label);
  } else text("snapshot","Checking for updates...");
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
    if (el("mode").value === "latest" && !latest) summary("Yahoo data unavailable","Choose Historical replay or check for updates.",true);
    if (el("mode").value === "latest") el("snapshot").textContent = latest
      ? `Update failed · Saved prices from ${latest.valuation_date} · See Data & method for premium sources`
      : "Yahoo snapshot unavailable. Choose Historical replay or retry.";
  } finally {
    fetching = false;
    el("refresh").disabled = false;
  }
}

function readWeights() {
  return archive.positions.map(p=>value("weight-"+p.ticker));
}
function validateWeights() {
  const sum=readWeights().reduce((a,b)=>a+b,0);
  const ok=Number.isFinite(sum)&&Math.abs(sum-100)<1e-7;
  text("total",Number.isFinite(sum)?"Total "+percent(sum)+(ok?"":" · Weights must add up to 100%."):"Fill in all six weights.");
  el("total").classList.toggle("warn",!ok);
  el("allocation").querySelector("[type=submit]").disabled=!ok;
}
function route() {
  const next=location.hash.slice(1);
  view=["exposure","history"].includes(next)?next:"decision";
  displaySnapshot();
}
async function start() {
  archive=await readFile("decision_snapshot");
  weights=archive.positions.map(p=>100*p.weight);
  coverage=Object.fromEntries(putSymbols().map(s=>[s,100*archive.positions.find(p=>p.ticker===s).protect]));
  el("shock").min=100*archive.shock_grid[0];
  el("shock").max=100*archive.shock_grid.at(-1);
  el("loss").max=archive.capital_usd;
  el("budget").max=archive.capital_usd*archive.cash_reserve;
  text("capital",money(archive.capital_usd)+" total · "+money(archive.capital_usd*archive.cash_reserve)+" in cash");
  archive.positions.forEach((p,i)=>input("weights","weight-"+p.ticker,p.ticker,weights[i]));
  putSymbols().forEach(s=>input("coverage","cover-"+s,s,coverage[s]));
  el("edit").onclick=()=>{
    archive.positions.forEach((p,i)=>el("weight-"+p.ticker).value=weights[i]);
    putSymbols().forEach(s=>el("cover-"+s).value=coverage[s]);
    validateWeights();
    el("portfolio").showModal();
  };
  el("allocation").oninput=validateWeights;
  el("allocation").onreset=()=>requestAnimationFrame(validateWeights);
  el("allocation").onsubmit=e=>{
    e.preventDefault();
    weights=readWeights();
    putSymbols().forEach(s=>coverage[s]=value("cover-"+s));
    el("portfolio").close();
    render();
  };
  document.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>b.closest("dialog").close());
  el("info").onclick=()=>{
    showSources();
    el("details").showModal();
  };
  document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{
    history.replaceState(null,"","#"+b.dataset.view);
    route();
  });
  window.addEventListener("hashchange",route);
  el("all").onclick=()=>{across=true;render();};
  el("selected").onclick=()=>{across=false;render();};
  el("mandate").onsubmit=e=>e.preventDefault();
  el("mandate").onreset=()=>requestAnimationFrame(render);
  el("mandate").oninput=e=>{
    if(e.target.id==="slide") el("shock").value=e.target.value;
    if(e.target.id==="shock") el("slide").value=e.target.value;
    render();
  };
  el("period").onchange=render;
  const narrow = matchMedia("(max-width:730px)");
  function labelModes() {
    el("mode").options[0].textContent=narrow.matches?"Replay":"Historical replay";
    el("mode").options[1].textContent=narrow.matches?"Yahoo":"Latest Yahoo snapshot";
  }
  narrow.addEventListener("change",labelModes);
  labelModes();
  el("mode").disabled=false;
  el("mode").onchange=()=>{
    const live=el("mode").value==="latest";
    el("period").value=live?"session":"6";
    displaySnapshot();
    if(live) refresh();
  };
  el("refresh").onclick=refresh;
  setInterval(()=>{if(el("mode").value==="latest"&&!document.hidden) refresh();},300000);
  const slide=Number(params.get("from"));
  if(Number.isInteger(slide)&&slide>0&&slide<=8) {
    el("present").href="./web/presentation.html#"+slide;
    text("present","Back to slide "+slide);
  }
  for(const key of ["shock","budget"]) {
    if(params.has(key)&&params.get(key)!=="") {
      el(key).value=params.get(key);
      if(!el(key).checkValidity()) el(key).value=el(key).defaultValue;
    }
  }
  el("slide").value=el("shock").value;
  route();
  if(params.get("mode")==="latest") {
    el("mode").value="latest";
    el("mode").onchange();
  }
}
start().catch(e=>{console.error(e);summary("Dashboard unavailable","Reload to try again.",true);});
