# /// script
# requires-python = ">=3.11"
# dependencies = ["reportlab>=4.4,<5"]
# ///
"""Build the web slides and their downloadable PDF from the same archived case."""
import json
from html import escape
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit

web = Path(__file__).parent / "web"
base = "https://anfedoro.github.io/tsi-bi/"
navy, blue, teal, ink, muted, rule = "#1f466f", "#2479b0", "#006b5d", "#152f46", "#41596b", "#d4dfe8"
course = "Business Intelligence and Data Visualisation"
date = "16 Dec 2026"
history = json.loads((web.parent / "data/decision_snapshot.json").read_text())
h = history["history"]
start = h["dates"].index("2026-04-17")
weights = {p["ticker"]: p["weight"] for p in history["positions"]}
series = [30000 + 970000 * sum(weights[t] * x / first for t, x, first in
          zip(h["tickers"], row, h["values"][start])) for row in h["values"][start:]]
peak = max(range(len(series)), key=series.__getitem__)
low = min(range(peak, len(series)), key=series.__getitem__)
assert round(series[-1]) == 1022539 and round(100*(series[low]/series[peak]-1), 1) == -8.0

# The presentation remains fixed to the archived case even as Yahoo data changes.
slides = [
    ("Portfolio Hedge Lab", "Can the client keep all six stocks?",
     "A portfolio manager wants to limit losses without selling shares by 20 Nov 2026.",
     [("$1 million", "Client portfolio"), ("$150,000", "Loss limit"), ("$10,000", "Hedge budget")],
     "At a 20% drop, which strategy meets both limits at the lowest cost?",
     "View the client scenario", "#decision"),
    ("Observed history", "A 2.3% gain hid an 8.0% drawdown",
     "A closing balance alone would hide the fall from May to July.",
     "line", "I used a line so the manager can follow the decline and the recovery.",
     "Explore price history", "#history"),
    ("Risk concentration", "Technology drives 90.5% of volatility",
     "The manager needs to know where to review protection first.",
     [("Share of capital",53.35,"53.4%"),("Share of volatility",90.45,"90.5%")],
     "I grouped the bars on one scale so the gap is visible without doing the maths.",
     "Compare risk groups", "#exposure"),
    ("Stress test", "How does a 20% drop affect each group?",
     "Together, these assumed price changes cost the unhedged portfolio $190,120.",
     [("-25%", "Technology"), ("-12%", "Utilities"), ("-15%", "Healthcare")],
     "Move the shock slider. Each marker follows the chosen scenario on its curve.",
     "Explore all shocks", "chart=curve#decision"),
    ("Hedge comparison", "Only target cover meets both limits",
     "At a 20% drop, only the $8,898 hedge keeps the loss below $150,000.",
     [("No hedge",190120,"$190,120"),("Half target",167929,"$167,929"),("Target cover",139598,"$139,598")],
     "I labelled the bars and marked the limit so the comparison works without colour.",
     "Compare strategies", "#decision"),
    ("Residual risk", "Protection saves $50,522 at a 20% drop",
     "At expiry, the puts pay when covered shares fall below their strike prices.",
     [("$59,420", "Put payout"), ("-$8,898", "Premiums and fees"), ("$50,522", "Net protection")],
     "At a 40% drop, the same portfolio still loses $244,640. The limit fails.",
     "Test a 40% drop", "shock=-40#decision"),
    ("Budget sensitivity", "A smaller budget changes the decision",
     "Keep the loss limit and the 20% shock fixed. Change only the budget.",
     [("$10,000", "Target cover qualifies"), ("$5,000", "No strategy qualifies")],
     "I put the verdict first. The manager sees when to revisit the budget with the client.",
     "Test a $5,000 budget", "budget=5000#decision"),
    ("Market update", "Does the same hedge still fit today?",
     "Check the market date and the option price basis before using the result.",
     [("Replay", "16 Oct 2026 prices"), ("Yahoo", "Latest available session")],
     "New premiums can change the verdict. The last trade only estimates the entry price.",
     "Check latest Yahoo data", "mode=latest#decision")
]
pdf = canvas.Canvas(str(web/"Hedge-Lab-TSI.pdf"), pagesize=(960,540), pageCompression=1)
pdf.setTitle("Portfolio Hedge Lab | Business Intelligence and Data Visualisation")
pdf.setAuthor("Andrejs Fjodorovs")
def label(x,y,s,size=18,color=ink,bold=False,right=False):
    pdf.setFillColor(HexColor(color))
    pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (pdf.drawRightString if right else pdf.drawString)(x,540-y,s)

def paragraph(x,y,s,width=858,size=20,color=ink):
    for line in simpleSplit(s,"Helvetica",size,width):
        label(x,y,line,size,color)
        y += size*1.27
    return y

def rect(x,y,w,height,color):
    pdf.setFillColor(HexColor(color))
    pdf.rect(x,540-y-height,w,height,stroke=0,fill=1)

def graph(items):
    if items == "line":
        points = [(18+810*i/(len(series)-1),149-(v-970000)/100000*121) for i,v in enumerate(series)]
        unit = 149-30000/100000*121
        pdf.saveState()
        pdf.translate(49,540-194)
        pdf.setStrokeColor(HexColor(muted))
        pdf.setDash(4,4)
        pdf.line(18,-unit,828,-unit)
        pdf.setDash()
        pdf.setStrokeColor(HexColor(teal))
        pdf.setLineWidth(2.6)
        pdf.lines([(x,-y,a,-b) for (x,y),(a,b) in zip(points,points[1:])])
        pdf.restoreState()
        coords = " ".join(f"{x:.2f},{y:.2f}" for x,y in points)
        svg = f'<svg role="img" aria-label="Portfolio value from April to October, showing the May peak and July low" viewBox="0 0 860 190"><path d="M18 {unit}H828" stroke="{muted}" stroke-dasharray="4 4"/><polyline points="{coords}" fill="none" stroke="{teal}" stroke-width="3"/>'
        for i,s,y,dx in [(0,"17 Apr",178,0),(peak,"$1,068,169",20,-35),(low,f"${series[low]:,.0f}",167,-42),(len(series)-1,"16 Oct",178,-52)]:
            x=points[i][0]+dx
            label(x+49,194+y,s,16,ink,True)
            svg+=f'<text x="{x}" y="{y}" font-size="16" fill="{ink}" font-weight="bold">{s}</text>'
        return svg+'</svg>'
    if len(items[0])==3:
        losses=len(items)==3
        scale=200000 if losses else 100
        html='<div class="bars">'
        for i,(name,v,amount) in enumerate(items):
            y=(238+50*i) if losses else (243+68*i)
            color=teal if i==len(items)-1 else "#496583"
            label(50,y+19,name,18,ink,True)
            rect(240,y,505,24,"#ebf0f4")
            rect(240,y,505*v/scale,24,color)
            label(900,y+19,amount,20,color,True,True)
            html+=f'<div><span>{name}</span><div class="rail"><i style="width:{v/scale*100}%;background:{color}"></i></div><b>{amount}</b></div>'
        if losses:
            rect(617,223,4,148,"#ffffff")
            rect(618,223,2,148,"#8d3f0b")
            label(570,217,"$150k limit",16,"#8d3f0b",True)
            html+='<div class="marker"><span>$150k limit</span></div>'
        return html+'</div>'
    html='<div class="metrics">'
    for i,(n,title) in enumerate(items):
        x=55+(440 if len(items)==2 else 295)*i
        if i: rect(x-20,232,1,87,rule)
        label(x,272,n,35,teal,True)
        label(x,307,title,18)
        html+=f'<div><strong>{n}</strong><span>{title}</span></div>'
    return html+'</div>'

parts=[]
for n,(topic,title,lead,items,note,cta,url) in enumerate(slides,1):
    link=f"?from={n}"+("" if url.startswith("#") else "&")+url
    rect(0,0,480,12,navy)
    rect(480,0,480,12,blue)
    label(50,53,course,16,navy,True)
    pdf.drawImage(str(web/"tsi.png"),788,467,width=128,height=60,mask="auto")
    rect(50,78,860,1,rule)
    label(50,105,topic,17,teal,True)
    label(50,143,title,32,ink,True)
    rect(51,168,7,7,teal)
    assert paragraph(69,178,lead,842,19)<205
    diagram=graph(items)
    rect(51,401,7,7,teal)
    assert paragraph(69,411,note,842,19,ink)<461
    label(50,488,cta+"  >",17,navy,True)
    pdf.linkURL(base+link,(46,43,330,75),relative=0)
    pdf.linkURL(base+link,(45,153,915,344),relative=0)
    label(910,488,"Andrejs Fjodorovs",16,muted,False,True)
    if n==8:
        label(50,452,"Sources include Yahoo Finance via yfinance, Fidelity Protective Put and TSI course lectures.",14,muted)
    rect(0,508,480,32,navy)
    rect(480,508,480,32,blue)
    for x,s in [(50,date),(390,"Riga, Latvia"),(853,f"{n} / {len(slides)}")]:
        label(x,530,s,15,"#ffffff")
    pdf.bookmarkPage(str(n))
    pdf.addOutlineEntry(title,str(n))
    pdf.showPage()
    parts.append(f'''<article id="slide-{n}" aria-labelledby="heading-{n}"{'' if n==1 else ' hidden'}>
      <div class="topic">{topic}</div>
      <h1 id="heading-{n}" tabindex="-1">{escape(title)}</h1>
      <p class="point">{escape(lead)}</p>
      <a class="diagram" href="../{escape(link)}" aria-label="{escape(cta)} via chart" aria-describedby="visual-{n}"><div id="visual-{n}">{diagram}</div></a>
      <p class="point">{escape(note)}</p>
{'<small>Sources include Yahoo Finance via yfinance, Fidelity Protective Put and TSI course lectures.</small>' if n==8 else ''}
      <a class="demo" href="../{escape(link)}">{escape(cta)} <span aria-hidden="true">&#8594;</span></a>
    </article>''')
pdf.save()
(web/"presentation.html").write_text(f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Portfolio Hedge Lab | TSI</title>
  <link rel="stylesheet" href="presentation.css">
</head>
<body>
  <header><span>{course}</span><img src="tsi.png" alt="Transport and Telecommunication Institute"></header>
  <main>
    {"".join(parts)}
  </main>
  <nav aria-label="Slide controls">
    <span>Andrejs Fjodorovs</span>
    <a href="Hedge-Lab-TSI.pdf" download>Download PDF</a>
    <button id="prev" aria-label="Previous slide">&#8592;</button>
    <output id="page" aria-label="Slide number">1 / {len(slides)}</output>
    <button id="next" aria-label="Next slide">&#8594;</button>
  </nav>
  <footer><span>{date}</span><span>Riga, Latvia</span><span>Portfolio Hedge Lab</span></footer>
  <script src="presentation.js"></script>
</body>
</html>
''',encoding="utf-8")
