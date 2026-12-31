"""Explicitly synthetic, reproducible fixture. No actual stock quotes or posts."""
import numpy as np
import pandas as pd
from .config import ASSETS

def make_demo(asof):
    rng=np.random.default_rng(24)
    frames=[];texts=[]
    dates=pd.bdate_range(end=asof.normalize().tz_localize(None),periods=220)
    for j,a in enumerate(ASSETS):
        close_time=8 if a.exchange=="HKEX" else 6
        cutoff=pd.DatetimeIndex(dates,tz="UTC")+pd.Timedelta(hours=close_time,minutes=30 if a.exchange=="KRX" else 0)
        cutoff=cutoff[cutoff<=asof]
        baseline=100+j*14 if a.exchange=="HKEX" else 38000+(j-5)*12500
        signal=rng.choice([-1,0,1],size=len(cutoff),p=[.35,.30,.35])
        returns=rng.normal(.0004,.011,len(cutoff))
        returns[1:]+=signal[:-1]*.006
        prices=baseline*np.exp(np.cumsum(returns))
        opens=prices*(1+rng.normal(0,.002,len(prices)))
        high=np.maximum(opens,prices)*(1+rng.uniform(.002,.012,len(prices)))
        low=np.minimum(opens,prices)*(1-rng.uniform(.002,.012,len(prices)))
        frames.append(pd.DataFrame({"ticker":a.ticker,"session":cutoff.strftime("%Y-%m-%d"),"cutoff":cutoff,
                   "open":opens,"close":prices,"high":high,"low":low,"volume":rng.integers(2000000,10000000,len(prices)),"split":0.0}))
        for i,c in enumerate(cutoff):
            if c<asof-pd.Timedelta(days=10):continue
            for k,src in enumerate((*a.sources,"Exa News")):
                for m in range(1 if k==2 else 2+(i+j+k)%4):
                    s=int(signal[i]) if rng.random()>.2 else int(rng.choice([-1,0,1]))
                    label={-1:"DEMO_NEGATIVE",0:"DEMO_NEUTRAL",1:"DEMO_POSITIVE"}[s]
                    stamp=c-pd.Timedelta(hours=1+k,minutes=m)
                    if stamp<asof-pd.Timedelta(days=10):continue
                    texts.append({"ticker":a.ticker,"source":src,"kind":"news" if k==2 else "social",
                         "published_at":stamp,"observed_at":stamp,"timestamp_precision":"synthetic","text":f"{label} synthetic fixture {a.name} {i}-{k}-{m}",
                         "url":f"demo://{a.ticker}/{i}/{k}/{m}","likes":int(rng.integers(1,60)) if k<2 else None,
                         "reposts":int(rng.integers(0,10)) if k<2 else None,"views":int(rng.integers(90,8000)) if k<2 else None,
                         "followers":int(rng.integers(1,3000)) if k<2 else None})
    return pd.concat(frames,ignore_index=True),texts
