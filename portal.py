"""Read-only local analytics portal. Run: python3 portal.py."""
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, parse_qs, urlparse
import argparse, csv, html, io, json, math, sqlite3, tempfile

ROOT=Path(__file__).resolve().parent
def read_csv(path):
    with open(path,newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def query(conn,sql):
    cur=conn.execute(sql); keys=[c[0] for c in cur.description]
    return [dict(zip(keys,row)) for row in cur.fetchall()]
def money(v): return f"${float(v):,.2f}"
def pct(a,b=1): return f"{a/b:.1%}" if b else "—"
def agg(rows,key,value=None):
    sums=defaultdict(float)
    for r in rows: sums[str(r[key])]+=float(r[value]) if value else 1
    return sorted(sums.items(),key=lambda x:x[1],reverse=True)
def chart(title,data,fmt="number"): return dict(title=title,data=list(data),fmt=fmt)
def page(title,desc,metrics=(),rows=(),filters=(),charts=(),notes=(),columns=None):
    rows=list(rows)
    return dict(title=title,desc=desc,metrics=list(metrics),rows=rows,filters=list(filters),charts=list(charts),notes=list(notes),columns=columns or list(dict.fromkeys(k for r in rows for k in r)))
def project(name,subtitle,accent,source,pages): return dict(name=name,subtitle=subtitle,accent=accent,source=source,pages=pages)
def E(v): return html.escape(str(v if v is not None else "—"),quote=True)
def label(v): return str(v).replace("_"," ").title()
def display(v):
    if v is None:return "—"
    if isinstance(v,float):return f"{v:,.4f}".rstrip("0").rstrip(".")
    if isinstance(v,(dict,list)):return json.dumps(v,ensure_ascii=False,default=str)
    return str(v)
def url(params,**changes):
    q=dict(params);q.update(changes)
    return "?"+urlencode({k:v for k,v in q.items() if v not in ("",None)})
def visible(app,p):
    key=p.get("page","overview");key=key if key in app["pages"] else next(iter(app["pages"]))
    pg=app["pages"][key];rows=list(enumerate(pg["rows"]))
    term=p.get("q","").strip().casefold()
    if term: rows=[(i,r) for i,r in rows if term in " ".join(display(v) for v in r.values()).casefold()]
    for k in pg["filters"]:
        if p.get("f_"+k):rows=[(i,r) for i,r in rows if str(r.get(k))==p["f_"+k]]
    sort=p.get("sort","")
    if sort in pg["columns"]:
        def sk(pair):
            v=pair[1].get(sort)
            try:return (0,float(v))
            except (TypeError,ValueError):return (1,display(v).casefold())
        rows.sort(key=sk,reverse=p.get("dir")=="desc")
    return key,pg,rows
CSS="""
:root{--accent:#007e76;--ink:#192b46;--muted:#65758a;--border:#dbe3ed;--bg:#edf2f8}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,sans-serif;color:var(--ink);background:var(--bg)}
a{color:inherit;text-decoration:none}a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
aside{position:fixed;inset:0 auto 0 0;width:248px;background:#142338;color:#ccdaeb;padding:24px 17px;overflow:auto;display:flex;flex-direction:column}
.brand{font-size:21px;font-weight:750;color:white;letter-spacing:-.6px;line-height:1.25;margin:8px 8px 6px}.brand:before{content:"";display:block;width:30px;height:30px;background:var(--accent);border:4px solid #ffffff45;border-radius:10px;margin-bottom:16px;transform:rotate(-8deg)}
.sub{font-size:12px;color:#aabbd0;margin:0 8px 30px}nav{display:grid;gap:4px}nav a{padding:12px;border-radius:7px;font-size:14px;font-weight:550}nav a.active{color:white;background:#ffffff19;box-shadow:inset 3px 0 var(--accent)}nav a:hover{background:#ffffff14}.local{margin-top:auto;padding:22px 8px 0;font-size:12px;color:#9aacbf}
main{margin-left:248px;max-width:1700px;padding:28px 36px 52px}.top{display:flex;justify-content:space-between;align-items:center;gap:20px;border-bottom:1px solid var(--border);padding-bottom:17px;margin-bottom:27px;font-size:12px;color:var(--muted)}.source{max-width:55%;text-align:right}.dot{color:var(--accent);font-weight:800}
h1{font-size:34px;line-height:1.15;letter-spacing:-1px;margin:0 0 8px}h2{font-size:18px;margin:0 0 14px}p{margin:0 0 16px;color:var(--muted)}.lead{max-width:900px}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:14px;margin:22px 0}.metric,.panel{background:white;border:1px solid var(--border);border-radius:12px;box-shadow:0 2px 8px #253c6510}.metric{padding:18px;min-height:99px}.metric span{color:var(--muted);font-size:12px}.metric strong{display:block;font-size:25px;letter-spacing:-.7px;margin-top:6px;overflow-wrap:anywhere}.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin:16px 0}.panel{padding:18px;margin:16px 0;min-width:0}.charts .panel{margin:0}.barrow{display:grid;grid-template-columns:minmax(75px,1fr) 2fr auto;gap:9px;align-items:center;margin:12px 0;font-size:12px}.barrow span{overflow-wrap:anywhere}.track{height:10px;background:#e6ebf1;border-radius:5px;overflow:hidden}.bar{height:100%;background:var(--accent);border-radius:5px}.negative{background:#cc6b44}.notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}.notes p{margin:0;white-space:pre-line}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:end;margin-bottom:12px}.toolbar label{display:grid;font-size:12px;color:var(--muted);gap:4px}.toolbar input,.toolbar select,button,.btn{font:inherit;border:1px solid var(--border);padding:9px 12px;border-radius:7px;background:white;color:var(--ink)}button,.btn{cursor:pointer;display:inline-block;font-weight:600}.primary{background:var(--accent);border-color:var(--accent);color:white}.btn:hover,button:hover{filter:brightness(.96)}.wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px;white-space:nowrap}th,td{text-align:left;border-bottom:1px solid #e9eef3;padding:11px 10px;max-width:320px;overflow:hidden;text-overflow:ellipsis}th{color:#52647d;background:#f6f8fa;font-size:12px}tbody tr:hover{background:#f2f7fb}td a{color:var(--accent);font-weight:650}td:last-child{width:80px}.pager{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:14px;color:var(--muted);font-size:13px}.detailgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}.detailgrid div{background:#f7f9fc;padding:10px;border-radius:6px;overflow-wrap:anywhere}.detailgrid small{display:block;color:var(--muted)}.empty{padding:25px;text-align:center;color:var(--muted)}footer{font-size:12px;color:var(--muted);margin-top:26px}
@media(max-width:760px){aside{position:static;width:auto;padding:14px}aside .brand:before{display:none}.brand{font-size:19px}.sub,.local{display:none}nav{display:flex;flex-wrap:wrap}nav a{padding:8px}main{margin:0;padding:22px 14px}.top{margin-bottom:18px}h1{font-size:28px}.charts{grid-template-columns:1fr}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.metric{padding:13px}.metric strong{font-size:21px}}
"""
def render(app,p):
    key,pg,rows=visible(app,p);base={**p,"page":key}
    n=len(rows)
    try:ix=max(1,min(int(p.get("p",1)),max(1,math.ceil(n/30))))
    except ValueError:ix=1
    nav="".join(f'<a href="?page={E(k)}" class="{"active" if k==key else ""}" {"aria-current=page" if k==key else ""}>{E(v["title"])}</a>' for k,v in app["pages"].items())
    metrics="".join(f'<article class="metric"><span>{E(k)}</span><strong>{E(v)}</strong></article>' for k,v in pg["metrics"])
    charts=[]
    for c in pg["charts"]:
        data=c["data"][:15];mx=max([abs(float(v)) for _,v in data]+[1])
        bars=""
        for k,v in data:
            val=money(v) if c["fmt"]=="money" else (pct(v) if c["fmt"]=="percent" else display(v))
            bars+=f'<div class="barrow"><span>{E(k)}</span><div class="track"><div class="bar {"negative" if v<0 else ""}" style="width:{abs(v)/mx*100:.2f}%"></div></div><strong>{E(val)}</strong></div>'
        charts.append(f'<section class="panel"><h2>{E(c["title"])}</h2>{bars or "<p>No records.</p>"}</section>')
    notes="".join(f'<section class="panel"><h2>{E(k)}</h2><p>{E(v)}</p></section>' for k,v in pg["notes"])
    detail=""
    if "detail" in p:
        try:
            i=int(p["detail"]);r=pg["rows"][i] if 0<=i<len(pg["rows"]) else None
        except ValueError:r=None
        if r is not None:detail='<section class="panel"><h2>Record details</h2><div class="detailgrid">'+''.join(f'<div><small>{E(label(k))}</small>{E(display(v))}</div>' for k,v in r.items())+f'</div><p style="margin-top:14px"><a class="btn" href="{E(url(base,detail=None))}">Close details</a></p></section>'
    table=""
    if pg["columns"]:
        form=f'<form class="toolbar" method="get"><input type="hidden" name="page" value="{E(key)}"><label>Search records<input name="q" value="{E(p.get("q",""))}" placeholder="Search…"></label>'
        for f in pg["filters"]:
            opts=sorted({str(r.get(f)) for r in pg["rows"]})
            form+=f'<label>{E(label(f))}<select name="f_{E(f)}"><option value="">All</option>'+''.join(f'<option {"selected" if p.get("f_"+f)==v else ""} value="{E(v)}">{E(v)}</option>' for v in opts)+'</select></label>'
        form+=f'<button class="primary">Apply</button><a class="btn" href="?page={E(key)}">Reset</a><a class="btn" href="{E(url(base,export="csv",detail=None,p=None))}">Download filtered CSV</a></form>'
        heads="".join(f'<th><a href="{E(url(base,sort=k,dir="desc" if p.get("sort")==k and p.get("dir")!="desc" else "asc",p=1,detail=None))}">{E(label(k))} {"▼" if p.get("sort")==k and p.get("dir")=="desc" else "↕"}</a></th>' for k in pg["columns"])
        trs=""
        for i,r in rows[(ix-1)*30:ix*30]:
            trs+="<tr>"+''.join(f'<td title="{E(display(r.get(k)))}">{E(display(r.get(k)))}</td>' for k in pg["columns"])+f'<td><a href="{E(url(base,detail=i,p=ix))}">Inspect</a></td></tr>'
        if not trs:trs=f'<tr><td colspan="{len(pg["columns"])+1}" class="empty">No matching records. Try clearing your filters.</td></tr>'
        prev=f'<a class="btn" href="{E(url(base,p=ix-1,detail=None))}">Previous</a>' if ix>1 else ""
        nxt=f'<a class="btn" href="{E(url(base,p=ix+1,detail=None))}">Next</a>' if ix*30<n else ""
        table=f'<section class="panel"><h2>Records</h2>{form}<div class="wrap"><table><thead><tr>{heads}<th>Details</th></tr></thead><tbody>{trs}</tbody></table></div><div class="pager"><span>{n:,} matching records · Page {ix} of {max(1,math.ceil(n/30))}</span><div>{prev} {nxt}</div></div></section>'
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(pg["title"])} | {E(app["name"])}</title><style>{CSS}:root{{--accent:{app["accent"]}}}</style></head><body><aside><div class="brand">{E(app["name"])}</div><div class="sub">{E(app["subtitle"])}</div><nav aria-label="Pages">{nav}</nav><div class="local">Local demonstration • Read-only<br>Project data, not a production service</div></aside><main><div class="top"><span>Analytics workspace / {E(pg["title"])}</span><span class="source"><span class="dot">●</span> {E(app["source"])}</span></div><h1>{E(pg["title"])}</h1><p class="lead">{E(pg["desc"])}</p><div class="metrics">{metrics}</div><div class="charts">{"".join(charts)}</div>{detail}{table}<div class="notes">{notes}</div><footer>Metrics describe the loaded snapshot. Table filters affect records and CSV exports; restart this portal to load changes.</footer></main></body></html>'
def handler(app):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urlparse(self.path)
            if u.path!="/":
                self.send_error(404);return
            p={k:v[-1] for k,v in parse_qs(u.query,keep_blank_values=True).items()}
            if p.get("export")=="csv":
                key,pg,rows=visible(app,p)
                buf=io.StringIO();writer=csv.DictWriter(buf,fieldnames=pg["columns"],extrasaction="ignore");writer.writeheader()
                def safe(v):
                    s=display(v)
                    return "'"+s if isinstance(v,str) and s.lstrip().startswith(("=","+","-","@","\t","\r")) else s
                writer.writerows({k:safe(r.get(k)) for k in pg["columns"]} for _,r in rows)
                body=buf.getvalue().encode();typ="text/csv; charset=utf-8"
            else:body=render(app,p).encode();typ="text/html; charset=utf-8"
            self.send_response(200);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(body)))
            self.send_header("X-Content-Type-Options","nosniff")
            if p.get("export")=="csv":self.send_header("Content-Disposition",f'attachment; filename="{key}.csv"')
            self.end_headers();self.wfile.write(body)
    return Handler

def inspect_keys(rows, keys):
    """Keep the first observation as evidence, not as an automatic winner."""
    seen, issues = {}, []
    for position, row in enumerate(rows, 1):
        # Trim padding, but keep leading zeroes and case in business IDs.
        key = tuple(str(row[k]).strip() if row.get(k) is not None else "" for k in keys)
        first, fields = None, []
        if not all(key):
            reason = "Missing key"
            fields = [k for k, part in zip(keys, key) if not part]
        elif key in seen:
            first, prior = seen[key]
            fields = sorted(k for k in prior.keys() | row.keys() if prior.get(k) != row.get(k))
            reason = "Conflict" if fields else "Replay"
        else:
            seen[key] = position, row
            continue
        issues.append(dict(record=position, issue=reason, identity=" / ".join(key),
                           first_seen=first, fields=", ".join(fields)))
    return issues



def decision_rows(rows):
    groups = defaultdict(Counter)
    for r in rows:
        status = r["status"]
        if status == "CURRENCY_MISMATCH":
            continue
        currency = r["transaction_currency"] or r["settlement_currency"]
        bucket = groups[currency]
        if status == "AMOUNT_MISMATCH":
            # Opposite errors can net to zero even when both need review.
            delta = int(r["difference_cents"])
            bucket["net"] += delta
            bucket["gross"] += abs(delta)
        elif status == "MISSING_SETTLEMENT":
            bucket["unsettled"] += abs(int(r["transaction_cents"]))
        elif status == "MISSING_TRANSACTION":
            bucket["orphan"] += abs(int(r["settlement_cents"]))
    for currency, b in groups.items():
        yield dict(currency=currency, gross_gap_cents=b["gross"], net_gap_cents=b["net"],
                   unsettled_cents=b["unsettled"], orphan_settlement_cents=b["orphan"])


def add_analysis(app):
    pages = app["pages"]
    decisions = list(decision_rows(pages["records"]["rows"]))
    pages["analysis"] = page("Settlement exposure",
        "Gross gaps cannot cancel each other out. Missing records are shown separately. Currency conflicts are excluded.", rows=decisions, filters=["currency"],
        charts=[chart("gross gap cents by currency (up to 15 groups)",
                      agg(decisions, "currency", "gross_gap_cents"), "number")])

    return app


def add_audit(app, source, keys):
    pages = app["pages"]
    dataset = pages[source]
    rows = dataset["rows"]
    issues = inspect_keys(rows, keys)
    columns = ["record", "issue", "identity", "first_seen", "fields"]
    counts = Counter(r["issue"] for r in issues)
    pages["audit"] = page("Key audit", dataset["title"] + " · Key: " + " + ".join(keys),
        [("Rows inspected", len(rows)), ("Missing keys", counts["Missing key"]),
         ("Exact replays", counts["Replay"]), ("Conflicts", counts["Conflict"])],
        issues, ["issue"], columns=columns, notes=[
            ("How to investigate", "Record numbers refer to the original snapshot before filtering. Compare conflicts with the first observation before choosing a version. No rows are removed.")])

    # Work on a separate fixture: never inject a bad row into the source or its KPIs.
    original = {k: "A" for k in keys}
    original["revision"] = 1
    sample = [original, original.copy(), dict(original, revision=2),
              {**original, keys[-1]: " "}]
    pages["lab"] = page("Replay lab", "Simulation only · One original row followed by three faulty inputs.",
        rows=inspect_keys(sample, keys), filters=["issue"], columns=columns,
        notes=[("Replay", "An identical retry should not be counted twice."),
               ("Conflict", "Revision changed from 1 to 2. Check source ordering before updating."),
               ("Missing key", "A blank identifier cannot safely be matched. Request a corrected record.")])
    return app

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--port",type=int,default=PORT)
    if "configure_args" in globals():configure_args(ap)
    args=ap.parse_args();app=add_audit(add_analysis(load_project(args)), "records", ["transaction_id"])
    server=ThreadingHTTPServer(("127.0.0.1",args.port),handler(app))
    print(f'{app["name"]}: http://127.0.0.1:{args.port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


PORT = 8772

def load_project(args=None):
    path = ROOT / "reconciliation_output.csv"
    if not path.exists():
        path = ROOT / "sample_reconciliation.csv"
    rows = read_csv(path)
    exceptions = [r for r in rows if r["status"] != "MATCHED"]
    # A missing settlement is not a zero-dollar settlement. Keep it out of the variance.
    gaps = Counter()
    for r in exceptions:
        if r["status"] == "AMOUNT_MISMATCH" and r["transaction_currency"] == r["settlement_currency"]:
            gaps[r["transaction_currency"]] += int(r["difference_cents"])
    return project("Settlement review", "Bank operations", "#006c61", path.name, {
        "overview": page("Overview", "Transaction and settlement controls",
            [("Transactions", len(rows)), ("Exceptions", len(exceptions)),
             ("Match rate", pct(len(rows)-len(exceptions), len(rows)))],
            charts=[chart("Outcome counts", agg(rows, "status"))]),
        "records": page("Ledger", "Amounts in cents", rows=rows, filters=["status", "transaction_currency"]),
        "exceptions": page("Exceptions", "Review missing records and mismatches separately.",
            rows=exceptions, filters=["status"]),
        "variance": page("Net variance", "Settlement minus transaction for comparable amount mismatches only.",
            rows=[dict(currency=k, difference_cents=v) for k,v in sorted(gaps.items())])
    })

if __name__ == "__main__":
    main()
