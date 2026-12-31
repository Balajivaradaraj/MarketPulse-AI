"""Multilingual scoring. Demo uses an explicit fixture lexicon, never production."""
import numpy as np
import pandas as pd
from .config import SENTIMENT_MODEL, TEXT_FIELDS

def score_texts(rows, demo=False):
    df=pd.DataFrame(rows)
    if df.empty:return pd.DataFrame(columns=TEXT_FIELDS)
    df=df.drop_duplicates(["ticker","source","url"]).copy()
    df=df.drop_duplicates(["ticker","kind","text"]).reset_index(drop=True)
    if demo:
        score=df["text"].map(lambda t: 0.85 if "DEMO_POSITIVE" in t else -0.85 if "DEMO_NEGATIVE" in t else 0.0)
        df["sentiment"]=score
        df["confidence"]=1.0 # fixture label only, not model confidence
    else:
        from transformers import pipeline
        classifier=pipeline("text-classification",model=SENTIMENT_MODEL,device=-1)
        values={"very negative":-1.0,"negative":-0.5,"neutral":0.0,"positive":0.5,"very positive":1.0}
        labels=classifier(df["text"].tolist(),top_k=None,truncation=True,max_length=512,batch_size=8)
        scores=[];confidence=[]
        for row in labels:
            probs={v["label"].lower().replace("_"," "):v["score"] for v in row}
            if set(probs)!=set(values):raise RuntimeError("Unexpected sentiment model labels: "+str(list(probs)))
            scores.append(sum(values[k]*v for k,v in probs.items()))
            confidence.append(max(probs.values()))
        df["sentiment"]=np.clip(scores,-1,1);df["confidence"]=confidence
    for col in ["published_at","observed_at"]:df[col]=pd.to_datetime(df[col],utc=True)
    return df.reindex(columns=TEXT_FIELDS)
