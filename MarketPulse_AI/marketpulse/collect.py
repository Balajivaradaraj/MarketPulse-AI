"""Live ingestion. Public posts only; no credentialed scraping or silent sample fallback."""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import pandas as pd
from .config import ASSETS, BY_TICKER, DOMAINS, SEARCH_ACTOR, PAGE_ACTOR, SOCIAL_DAYS, TEXT_FIELDS

ROOT = Path(__file__).resolve().parent
UTC = "UTC"

def http_json(url, method="GET", payload=None, headers=None, timeout=120):
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = Request(url, data=data, method=method, headers={"Content-Type":"application/json", **(headers or {})})
    try:
        with urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except HTTPError as e:
        # Do not echo the request or authorization headers.
        raise RuntimeError(f"HTTP {e.code} from {urlsplit(url).hostname}") from None

def run_actor(actor, payload, token, audit):
    base = "https://api.apify.com/v2"
    headers = {"Authorization": f"Bearer {token}"}
    cap = float(os.getenv("APIFY_MAX_CHARGE_USD", "1.50"))
    if cap <= 0: raise ValueError("APIFY_MAX_CHARGE_USD must be positive.")
    opts = urlencode({"waitForFinish": 60, "timeout": 300, "maxTotalChargeUsd": cap})
    run = http_json(f"{base}/acts/{actor.replace('/', '~')}/runs?{opts}", "POST", payload, headers)["data"]
    item = {"actor":actor,"run_id":run["id"],"dataset_id":run.get("defaultDatasetId"),"status":run["status"]}
    audit.append(item)
    for _ in range(35):
        if run["status"] not in {"READY","RUNNING","TIMING-OUT","ABORTING"}: break
        time.sleep(5)
        run = http_json(f"{base}/actor-runs/{run['id']}?waitForFinish=10", headers=headers)["data"]
    item.update(status=run["status"], dataset_id=run.get("defaultDatasetId"))
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(f"Apify actor {actor}: {run['status']}; run ID {run['id']}")
    ds = run["defaultDatasetId"]
    return http_json(f"{base}/datasets/{ds}/items?clean=true&format=json", headers=headers)

def canonical(url):
    p = urlsplit(str(url))
    q = urlencode(sorted((k,v) for k,v in parse_qsl(p.query) if k in {"code","nid","id","articleId"}))
    return urlunsplit((p.scheme,p.netloc.lower(),p.path.rstrip("/"),q,""))

def valid_source(source,url):
    p=urlsplit(str(url))
    host=(p.hostname or "").lower()
    if p.scheme!="https": return False
    allowed={"LIHKG":("lihkg.com",),"Moomoo":("moomoo.com",),"Naver Finance":("finance.naver.com","stock.naver.com"),"Blind":("teamblind.com",)}
    if not any(host==x or host.endswith("."+x) for x in allowed[source]): return False
    return {"LIHKG":"/thread/" in p.path,"Moomoo":"/community/feed/" in p.path,
            "Naver Finance":"board_read" in p.path or "/discussion/" in p.path,
            "Blind":"/kr/post/" in p.path}[source]

def counts(value):
    if value is None or isinstance(value,bool): return None
    s=str(value).strip().replace(",","").replace(" ","")
    m=re.fullmatch(r"(\d+(?:\.\d+)?)([KkMm萬万천만]?)",s)
    if not m:return None
    return int(float(m[1])*{"":1,"k":1000,"m":1000000,"萬":10000,"万":10000,"천":1000,"만":10000}[m[2].lower()])

def parse_stamp(value, observed, tz, excerpt=""):
    """Accept machine or recognizable explicit dates; ambiguous dates/relative times are dropped."""
    if isinstance(value,(int,float)):
        if value>1e12:return pd.to_datetime(value,unit="ms",utc=True)
        if value>1e9:return pd.to_datetime(value,unit="s",utc=True)
    s=str(value or "").strip()
    if re.fullmatch(r"\d{10,13}",s):return parse_stamp(int(s),observed,tz)
    s=re.sub(r"^(?:작성일|發表於|发表于)\s*","",s)
    # A displayed age (e.g. "2시간 전") is a conservative latest possible publication
    # instant, not an exact clock time. Never infer an unlabeled date from body content.
    relative=re.search(r"(?:작성일)\s*(\d+)\s*(분|시간|일)(?:\s*전)?",str(value or "")+" "+excerpt)
    if relative:
        unit={"분":"minutes","시간":"hours","일":"days"}[relative[2]]
        return observed-pd.Timedelta(**{unit:int(relative[1])})
    if re.search(r"작성일\s*어제",str(value or "")+" "+excerpt):
        local=observed.tz_convert(tz)
        return (local.normalize()-pd.Timedelta(microseconds=1)).tz_convert("UTC")
    candidates=[s]
    # Full date with clock only: avoid assuming midnight for a date-only record.
    m=re.search(r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})\.?\s+(\d{1,2}):(\d{2})(?::(\d{2}))?",s+" "+(excerpt[:900] if not s else ""))
    if m:candidates.append(f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d} {m[4]}:{m[5]}:{m[6] or '00'}")
    for c in candidates:
        if not re.search(r"20\d{2}.*\d{1,2}:\d{2}",c):continue
        try:
            t=pd.Timestamp(c)
            return (t.tz_localize(tz) if t.tzinfo is None else t).tz_convert(UTC)
        except (ValueError,TypeError):pass
    local=observed.tz_convert(tz)
    for source_text in [s,excerpt[:900] if not s else ""]:
        md=re.search(r"(?:^|[·\s])(\d{1,2})[/-](\d{1,2})\s+(\d{1,2}):(\d{2})(?:\b|$)",source_text)
        en=re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2})\s+(\d{1,2}):(\d{2})",source_text,re.I)
        if md or en:
            try:
                month=int(md[1]) if md else time.strptime(en[1].title(),"%b").tm_mon
                day=int((md or en)[2]);hour=int((md or en)[3]);minute=int((md or en)[4])
                t=pd.Timestamp(year=local.year,month=month,day=day,hour=hour,minute=minute,tz=tz)
                if t>local:t=t.replace(year=local.year-1)
                if t>=local-pd.Timedelta(days=SOCIAL_DAYS+1):return t.tz_convert(UTC)
            except (ValueError,TypeError):pass
    return pd.NaT

def related(text,a):
    s=text.casefold()
    names=[a.name.casefold(), *a.local.casefold().split(),a.ticker.lower(),a.code]
    # Short English aliases are only matched as words.
    return any((n in s if len(n)>3 or not n.isascii() else re.search(r"\b"+re.escape(n)+r"\b",s)) for n in names)

def normalize_page(page,asof):
    source=page.get("source")
    url=page.get("url","")
    if page.get("listing") or source not in DOMAINS or not valid_source(source,url):return []
    title=str(page.get("title") or "").strip()
    body=str(page.get("text") or "").strip()
    if len(body)<8:return []
    text=" ".join(dict.fromkeys([title,body])).strip()[:5000]
    observed=pd.to_datetime(page.get("observed_at"),utc=True,errors="coerce")
    if pd.isna(observed):observed=asof
    rows=[]
    for ticker in page.get("tickers") or []:
        a=BY_TICKER.get(ticker)
        if not a or source not in a.sources or not related(text,a):continue
        stamp=parse_stamp(page.get("published_at"),observed,a.timezone,page.get("page_excerpt",""))
        if pd.isna(stamp) or not asof-pd.Timedelta(days=SOCIAL_DAYS)<=stamp<=asof:continue
        rows.append(dict(ticker=ticker,source=source,kind="social",published_at=stamp,observed_at=observed,
                         text=text,url=canonical(url),timestamp_precision="approximate_latest" if re.search(r"작성일\s*(?:어제|\d+\s*(?:분|시간|일))",str(page.get("published_at") or "")+" "+page.get("page_excerpt","")) else "displayed_clock",**{k:counts(page.get(k)) for k in ["likes","reposts","views","followers"]}))
    return rows

def collect_social(asof,token,audit,seeds=None):
    query_map={}
    after=(asof-pd.Timedelta(days=SOCIAL_DAYS)).strftime("%Y-%m-%d")
    # Two queries per source: ticker/cashtag and localized financial keyword.
    for a in ASSETS:
        for source in a.sources:
            site=DOMAINS[source]
            if source=="Moomoo":site="moomoo.com" # includes localized /hans/community/feed
            q1=f'site:{site} ("{a.code}" OR "${a.ticker}") after:{after}'
            q2=f'site:{site} ({ " OR ".join(chr(34)+x+chr(34) for x in [a.name,*a.local.split()]) }) ' + ("股票" if a.exchange=="HKEX" else "주식") + f" after:{after}"
            query_map[q1]=(a.ticker,source);query_map[q2]=(a.ticker,source)
    results=run_actor(SEARCH_ACTOR,{"queries":"\n".join(query_map),"maxPagesPerQuery":1},token,audit)
    found={}
    limit=int(os.getenv("MAX_LINKS_PER_SOURCE","6"))
    for page in results:
        term=(page.get("searchQuery") or {}).get("term")
        if term not in query_map:continue
        t,s=query_map[term]
        for item in page.get("organicResults") or []:
            url=item.get("url","")
            if valid_source(s,url):
                found.setdefault((t,s),[]).append(canonical(url))
    for t,by_source in (seeds or {}).items():
        if t not in BY_TICKER:continue
        for s,urls in by_source.items():
            if s in BY_TICKER[t].sources:
                found.setdefault((t,s),[])[:0]=[canonical(x) for x in urls if valid_source(s,x)]
    starts={}
    for (t,s),urls in found.items():
        for url in list(dict.fromkeys(urls))[:limit]:
            k=(s,url)
            starts.setdefault(k,[]).append(t)
    audit.append({"stage":"discovery","queries":len(query_map),"pages":len(starts),"candidates":[{"ticker":t,"source":s,"count":len(set(urls))} for (t,s),urls in found.items()]})
    # Naver's ticker-specific public discussion pages supplement SERP indexing.
    for a in ASSETS:
        if a.exchange=="KRX":
            starts[("Naver Finance",f"https://finance.naver.com/item/board.naver?code={a.code}")]=[a.ticker]
            starts[("Naver Finance",f"https://m.stock.naver.com/domestic/stock/{a.code}/discussion")]=[a.ticker]
    if not starts:return [],[]
    payload={"startUrls":[{"url":u,"userData":{"source":s,"tickers":ts}} for (s,u),ts in starts.items()],
             "pageFunction":(ROOT/"page_function.js").read_text(),
             "runMode":"PRODUCTION","respectRobotsTxtFile":True,"linkSelector":"",
             "maxConcurrency":4,"maxPagesPerCrawl":len(starts)+10*limit,"maxRequestRetries":1,
             "pageLoadTimeoutSecs":30,"pageFunctionTimeoutSecs":20,"waitUntil":["domcontentloaded","networkidle2"]}
    pages=run_actor(PAGE_ACTOR,payload,token,audit)
    rows=[row for page in pages for row in normalize_page(page,asof)]
    return rows,pages

def collect_news(asof,key,audit):
    rows=[]
    for a in ASSETS:
        payload={"query":f"{a.name} {a.local} stock earnings company market news {a.exchange}",
                 "category":"news","numResults":int(os.getenv("EXA_RESULTS","8")),
                 "startPublishedDate":(asof-pd.Timedelta(days=SOCIAL_DAYS)).isoformat(),
                 "endPublishedDate":asof.isoformat(),"contents":{"highlights":True}}
        try:
            data=http_json("https://api.exa.ai/search","POST",payload,{"x-api-key":key})
            n=0
            for result in data.get("results",[]):
                stamp=parse_stamp(result.get("publishedDate"),asof,"UTC")
                text=" ".join([str(result.get("title") or ""), *[str(x) for x in result.get("highlights",[])]]).strip()
                if pd.isna(stamp) or not asof-pd.Timedelta(days=SOCIAL_DAYS)<=stamp<=asof or len(text)<10 or not related(text,a) or not result.get("url"):continue
                rows.append(dict(ticker=a.ticker,source="Exa News",kind="news",published_at=stamp,observed_at=pd.Timestamp.now(tz="UTC"),text=text[:4000],url=canonical(result["url"]),timestamp_precision="displayed_clock",likes=None,reposts=None,views=None,followers=None))
                n+=1
            audit.append({"stage":"exa","ticker":a.ticker,"count":n,"status":"ok"})
        except Exception as e:
            audit.append({"stage":"exa","ticker":a.ticker,"status":"error","error":str(e)})
    return rows

def collect_prices(asof,audit):
    import yfinance as yf
    import exchange_calendars as xc
    frames=[]
    for a in ASSETS:
        try:
            cal=xc.get_calendar(a.calendar)
            data=yf.Ticker(a.ticker).history(start=(asof-pd.Timedelta(days=460)).date().isoformat(),
                     end=(asof+pd.Timedelta(days=1)).date().isoformat(),auto_adjust=False,actions=True)
            rows=[]
            for d,r in data.iterrows():
                day=pd.Timestamp(d.date())
                if not cal.is_session(day):continue
                close=cal.session_close(day)
                if close>asof:continue
                # Model returns on raw prices, suppress target across split events later.
                vals={k.lower():float(r[k]) for k in ["Open","High","Low","Close","Volume"]}
                if not all(pd.notna(v) for v in vals.values()) or vals["close"]<=0:continue
                rows.append(dict(ticker=a.ticker,session=day.strftime("%Y-%m-%d"),cutoff=close,
                                 split=float(r.get("Stock Splits",0) or 0),**vals))
            if not rows:raise ValueError("No completed price bars")
            frames.append(pd.DataFrame(rows));audit.append({"stage":"prices","ticker":a.ticker,"count":len(rows),"status":"ok"})
        except Exception as e:audit.append({"stage":"prices","ticker":a.ticker,"status":"error","error":str(e)})
    if not frames:raise RuntimeError("No prices retrieved; inspect audit.json.")
    return pd.concat(frames,ignore_index=True)
