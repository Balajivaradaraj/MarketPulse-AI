import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
from .config import ASSETS

def safe(v):
    if isinstance(v,dict):return {str(k):safe(x) for k,x in v.items()}
    if isinstance(v,(list,tuple)):return [safe(x) for x in v]
    if isinstance(v,(np.integer,)):return int(v)
    if isinstance(v,(np.bool_,)):return bool(v)
    if isinstance(v,(float,np.floating)):return None if not math.isfinite(float(v)) else float(v)
    if v is None or pd.isna(v):return None
    if isinstance(v,(pd.Timestamp,)) or hasattr(v,"isoformat"):return v.isoformat()
    return v

def records(df):return safe(df.to_dict("records"))

def make_report(out,prices,texts,forecasts,comparisons,base,enhanced,asof,mode,audit):
    reports=[]
    coverage=[]
    for a in ASSETS:
        p=prices[prices.ticker==a.ticker].sort_values("cutoff")
        t=texts[texts.ticker==a.ticker] if not texts.empty else texts
        s=t[t.kind=="social"] if not t.empty else t
        n=t[t.kind=="news"] if not t.empty else t
        counts={src:int((t.source==src).sum()) for src in (*a.sources,"Exa News")}
        scores={src:float(t.loc[t.source==src,"sentiment"].mean()) if counts[src] else None for src in counts}
        social_scores=[scores[src] for src in a.sources if scores[src] is not None]
        avg=float(np.mean(social_scores)) if social_scores else None
        f=forecasts[forecasts.ticker==a.ticker] if not forecasts.empty else forecasts
        row=f.iloc[0].to_dict() if len(f) else {}
        cur=float(p.close.iloc[-1]) if len(p) else None
        # Report current social sentiment; separate from as-of-close features.
        row.update(ticker=a.ticker,name=a.name,exchange=a.exchange,currency=a.currency,current_price=cur,
                   social_sentiment=avg,news_sentiment=scores["Exa News"],source_counts=counts,source_scores=scores,
                   mentions=len(s),news_count=len(n),sources_covered=sum(counts[src]>0 for src in a.sources),
                   sentiment_direction="Unavailable" if avg is None else "Bullish" if avg>.1 else "Bearish" if avg<-.1 else "Neutral",
                   price_history=records(p.tail(35)[["session","close"]]) if len(p) else [],
                   sample_posts=records(t.sort_values("published_at",ascending=False).head(12)[["source","published_at","timestamp_precision","url","text","sentiment","likes","reposts","views","followers"]]) if len(t) else [])
        reports.append(row)
        coverage.append({"ticker":a.ticker,"exchange":a.exchange,**counts})
    data=safe({"mode":mode,"asof":asof,"assets":reports,"metrics":comparisons,"audit":audit,
                "backtest":records((enhanced if not enhanced.empty else base).tail(400)),
                "backtest_kind":"Sentiment + price (covered subset)" if not enhanced.empty else "Price-only (full history)"})
    (out/"report.json").write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
    (out/"ranking.csv").write_text(pd.DataFrame([{k:v for k,v in r.items() if k not in {"source_counts","source_scores","price_history","sample_posts"}} for r in records(pd.DataFrame(reports))]).sort_values(["exchange","mentions"],ascending=[True,False]).to_csv(index=False))
    pd.DataFrame(coverage).to_csv(out/"coverage.csv",index=False)
    template=(Path(__file__).resolve().parents[1]/"templates"/"dashboard.html").read_text()
    embedded=json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    (out/"dashboard.html").write_text(template.replace("/*__REPORT__*/",embedded))
    return data
