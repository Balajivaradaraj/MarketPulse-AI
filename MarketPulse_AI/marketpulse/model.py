"""UTC cutoff feature engineering and purged walk-forward validation."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .config import ASSETS,BY_TICKER

PRICE = ["ret1","ret5","ret10","ma_gap","volatility","range_pct","volume_ratio","rsi","krx"]
SENT = ["social_a","social_b","news","log_mentions_a","log_mentions_b","log_news"]
WINDOW_HOURS = 36

def make_features(prices,texts,asof):
    priced=prices.copy()
    priced["cutoff"]=pd.to_datetime(priced["cutoff"],utc=True)
    if not texts.empty:
        texts=texts.copy()
        texts["published_at"]=pd.to_datetime(texts.published_at,utc=True)
    frames=[]
    for ticker,p in priced.groupby("ticker"):
        a=BY_TICKER[ticker]
        p=p.sort_values("cutoff").drop_duplicates("cutoff").copy()
        c=p.close
        p["ret1"]=c.pct_change()
        p["ret5"]=c.pct_change(5)
        p["ret10"]=c.pct_change(10)
        p["ma_gap"]=c/c.rolling(20).mean()-1
        p["volatility"]=p.ret1.rolling(10).std()
        p["range_pct"]=(p.high-p.low)/c
        p["volume_ratio"]=np.log1p(p.volume)-np.log1p(p.volume.rolling(20).median())
        diff=c.diff()
        gain=diff.clip(lower=0).rolling(14).mean()
        loss=-diff.clip(upper=0).rolling(14).mean()
        p["rsi"]=((gain/(gain+loss)).fillna(.5)*100)
        p["krx"]=int(a.exchange=="KRX")
        p["support"]=p.low.rolling(20).min()
        p["resistance"]=p.high.rolling(20).max()
        p["target"]=c.shift(-1)/c-1
        p["target_close"]=c.shift(-1)
        p["target_cutoff"]=p.cutoff.shift(-1)
        # Avoid learning splits from unadjusted prices; exclude a 20-session lookback around splits.
        split=p.get("split",pd.Series(0,index=p.index)).fillna(0).ne(0)
        p.loc[split.rolling(21,min_periods=1).max().astype(bool),PRICE]=np.nan
        p.loc[split.shift(-1,fill_value=False),["target","target_close"]]=np.nan
        t=texts[texts.ticker==ticker] if not texts.empty else texts
        features=[]
        for cut in p.cutoff:
            vals={}
            for src,score,count in zip((*a.sources,"Exa News"),("social_a","social_b","news"),
                                        ("log_mentions_a","log_mentions_b","log_news")):
                w=t[(t.source==src)&(t.published_at>cut-pd.Timedelta(hours=WINDOW_HOURS))&(t.published_at<=cut)] if not t.empty else t
                vals[score]=w.sentiment.mean() if len(w) else 0.0
                vals[count]=np.log1p(len(w))
            # Historical features use only published timestamps and text. Current engagement snapshots NEVER enter model.
            vals["covered"]=all(vals[k]>0 for k in ["log_mentions_a","log_mentions_b","log_news"])
            # Complete trailing window inside 10-day acquisition boundary.
            vals["covered"]=vals["covered"] and cut-pd.Timedelta(hours=WINDOW_HOURS)>=asof-pd.Timedelta(days=10)
            features.append(vals)
        p=pd.concat([p.reset_index(drop=True),pd.DataFrame(features)],axis=1)
        p["date"]=p.cutoff.dt.date
        frames.append(p)
    return pd.concat(frames,ignore_index=True).replace([np.inf,-np.inf],np.nan)

def model_fit(train,cols):
    # Fixed alpha; no test-set hyperparameter tuning.
    return make_pipeline(StandardScaler(),Ridge(alpha=10)).fit(train[cols],train.target)

def predict_train(train, test, cols):
    return model_fit(train,cols).predict(test[cols])

def walk_forward(f, cols, min_rows, min_dates, max_dates=40):
    """Split globally by UTC date; training label must have matured before earliest test cutoff."""
    ready=f.dropna(subset=cols+["target","target_cutoff"]).copy()
    dates=sorted(ready.date.unique())
    results=[]
    for d in dates[-max_dates:]:
        test=ready[ready.date==d]
        train=ready[(ready.date<d)&(ready.target_cutoff<test.cutoff.min())]
        if len(train)<min_rows or train.date.nunique()<min_dates:continue
        pred=predict_train(train,test,cols)
        out=test[["ticker","date","cutoff","target_cutoff","close","target","target_close"]].copy()
        out["predicted_return"]=pred
        out["predicted_close"]=out.close*(1+pred)
        out["train_rows"]=len(train)
        out["latest_training_target"]=train.target_cutoff.max()
        results.append(out)
    return pd.concat(results,ignore_index=True) if results else pd.DataFrame()

def metrics(p):
    if p.empty:return None
    err=p.predicted_return-p.target
    return {"observations":len(p),"test_sessions":p.date.nunique(),"return_mae_pct":float(np.abs(err).mean()*100),
            "return_rmse_pct":float(np.sqrt((err**2).mean())*100),"direction_accuracy_pct":float((np.sign(p.predicted_return)==np.sign(p.target)).mean()*100)}

def baseline(p):
    out=p.copy()
    if not out.empty:out["predicted_return"]=0.0;out["predicted_close"]=out.close
    return out

def research(features):
    base=walk_forward(features,PRICE,100,30)
    covered=features[features.covered].copy()
    enhanced=walk_forward(covered,PRICE+SENT,15,2,10)
    same=walk_forward(covered,PRICE,15,2,10)
    # Same covered train/test dates make the ablation honest.
    eligible=not enhanced.empty and enhanced.date.nunique()>=2
    if not eligible: enhanced=pd.DataFrame();same=pd.DataFrame()
    comparisons={"price_only":metrics(base),"price_naive":metrics(baseline(base)),
                 "sentiment_model":metrics(enhanced),"matched_price_only":metrics(same),
                 "matched_naive":metrics(baseline(enhanced))}
    forecasts=[]
    for ticker,p in features.groupby("ticker"):
        latest=p.sort_values("cutoff").iloc[[-1]].copy()
        cut=latest.cutoff.iloc[0]
        if latest[PRICE].isna().any(axis=None):continue
        hist=features[(features.target_cutoff<=cut)&(features.cutoff<cut)].dropna(subset=PRICE+["target"])
        hist_social=hist[hist.covered].dropna(subset=PRICE+SENT)
        if len(hist)<100:continue
        social_ok=eligible and bool(latest.covered.iloc[0]) and len(hist_social)>=15 and hist_social.date.nunique()>=2
        model_name="Sentiment + price" if social_ok else "Price-only fallback"
        use=hist_social if social_ok else hist
        cols=PRICE+SENT if social_ok else PRICE
        pred=float(predict_train(use,latest,cols)[0])
        row=latest.iloc[0]
        forecasts.append({"ticker":ticker,"session":row.session,"cutoff":row.cutoff,"close":float(row.close),
                          "predicted_close":float(row.close*(1+pred)),"predicted_return":pred,
                          "direction":"UP" if pred>.001 else "DOWN" if pred<-.001 else "FLAT",
                          "model":model_name,"train_rows":len(use),"support":float(row.support),"resistance":float(row.resistance),
                          "position":"No live position","covered":bool(row.covered)})
    return pd.DataFrame(forecasts),base,enhanced,same,comparisons
