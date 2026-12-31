#!/usr/bin/env python3
import argparse,json,os,sys
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from marketpulse.collect import collect_social,collect_news,collect_prices
from marketpulse.demo import make_demo
from marketpulse.sentiment import score_texts
from marketpulse.model import make_features,research
from marketpulse.report import make_report,safe
from marketpulse.config import ASSETS,SEARCH_ACTOR,PAGE_ACTOR,SENTIMENT_MODEL

def main():
    ap=argparse.ArgumentParser(description="MarketPulse AI – reproducible stock sentiment research")
    ap.add_argument("--mode",choices=["demo","live","replay"],default="demo")
    ap.add_argument("--out",type=Path)
    ap.add_argument("--asof",help="UTC timestamp; demo or replay only")
    ap.add_argument("--seeds",type=Path,help="Optional public post URLs, same structure as seeds.example.json")
    ap.add_argument("--input",type=Path,help="Prior run directory for replay")
    args=ap.parse_args();load_dotenv()
    out=args.out or Path("output")/args.mode
    out.mkdir(parents=True,exist_ok=True)
    audit=[]
    asof=pd.Timestamp.now(tz="UTC") if not args.asof else pd.to_datetime(args.asof,utc=True)
    if args.mode=="live":
        if args.asof:ap.error("Live runs use the actual UTC acquisition time.")
        token=os.getenv("APIFY_TOKEN");key=os.getenv("EXA_API_KEY")
        if not token or not key:ap.error("Create .env from .env.example and supply APIFY_TOKEN and EXA_API_KEY locally.")
        seeds=json.loads(args.seeds.read_text()) if args.seeds else None
        print("1/5 Collecting public social posts via Apify...",flush=True)
        try:
            social,pages=collect_social(asof,token,audit,seeds)
            # Persist raw pages locally only; can contain public user content.
            (out/"apify_pages.json").write_text(json.dumps(pages,ensure_ascii=False,indent=2))
        except Exception as e:
            (out/"audit.json").write_text(json.dumps(safe(audit+[{"stage":"social","error":str(e)}]),indent=2))
            raise RuntimeError("Apify collection failed; audit.json saved. No demo data substituted.") from e
        print("2/5 Collecting news and completed daily price bars...",flush=True)
        rows=social+collect_news(asof,key,audit)
        prices=collect_prices(asof,audit)
    elif args.mode=="demo":
        prices,rows=make_demo(asof)
        audit=[{"stage":"demo","status":"synthetic fixtures; no services called"}]
    else:
        if not args.input:ap.error("--input is required for replay")
        meta=json.loads((args.input/"manifest.json").read_text())
        if args.asof and asof!=pd.Timestamp(meta["asof"]):ap.error("Replay must use original as-of")
        asof=pd.Timestamp(meta["asof"])
        prices=pd.read_csv(args.input/"prices.csv",parse_dates=["cutoff"])
        texts=pd.read_csv(args.input/"sentiment.csv",parse_dates=["published_at","observed_at"])
        audit=json.loads((args.input/"audit.json").read_text())
        audit.append({"stage":"replay","original_mode":meta["mode"]})
    (out/"audit.json").write_text(json.dumps(safe(audit),indent=2,ensure_ascii=False))
    print("3/5 UTC normalization and multilingual sentiment...",flush=True)
    if args.mode!="replay":
        (out/"raw_posts.json").write_text(json.dumps(safe(rows),ensure_ascii=False,indent=2))
        texts=score_texts(rows,demo=args.mode=="demo")
    mode=meta["mode"] if args.mode=="replay" else args.mode
    prices.to_csv(out/"prices.csv",index=False)
    texts.to_csv(out/"sentiment.csv",index=False)
    print("4/5 Computing features, purged walk-forward validation and predictions...",flush=True)
    features=make_features(prices,texts,asof)
    f,base,enh,same,m=research(features)
    for name,df in [("features",features),("forecasts",f),("backtest_price",base),("backtest_sentiment",enh),("backtest_matched_price",same)]:
        df.to_csv(out/(name+".csv"),index=False)
    print("5/5 Building static interactive visual report...",flush=True)
    data=make_report(out,prices,texts,f,m,base,enh,asof,mode,audit)
    manifest={"mode":mode,"asof":asof.isoformat(),"actors":[SEARCH_ACTOR,PAGE_ACTOR],"sentiment_model":SENTIMENT_MODEL if mode=="live" else "fixture labels",
              "assets":len(ASSETS),"forecast_count":len(f),"social_rows":int((texts.kind=="social").sum()),"news_rows":int((texts.kind=="news").sum()),
              "full_two_source_coverage":sum(x["sources_covered"]==2 for x in data["assets"]),
              "sentiment_validation_available":m["sentiment_model"] is not None}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2));print(f"Report: {out/'dashboard.html'}")
    if mode=="live" and (manifest["full_two_source_coverage"]<10 or manifest["forecast_count"]<10 or not manifest["sentiment_validation_available"] or any(x["news_count"]==0 for x in data["assets"])):
        print("INCOMPLETE LIVE COVERAGE – review coverage.csv and audit.json, add public seeds/retry before submitting.",file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":sys.exit(main())
