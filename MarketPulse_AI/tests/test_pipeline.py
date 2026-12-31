import unittest
import pandas as pd
from marketpulse.collect import counts,parse_stamp,normalize_page,valid_source
from marketpulse.demo import make_demo
from marketpulse.sentiment import score_texts
from marketpulse.model import make_features, research

class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.asof=pd.Timestamp("2026-12-30T18:00Z")
        cls.prices,rows=make_demo(cls.asof)
        cls.texts=score_texts(rows,demo=True)
        cls.features=make_features(cls.prices,cls.texts,cls.asof)
        cls.forecasts,cls.base,cls.enh,cls.same,cls.metrics=research(cls.features)
    def test_count_missing_and_units(self):
        self.assertIsNone(counts(None));self.assertEqual(counts("1.5萬"),15000);self.assertEqual(counts("24K"),24000)
    def test_timezone(self):
        self.assertEqual(parse_stamp("2026.12.30 15:30",self.asof,"Asia/Seoul"),pd.Timestamp("2026-12-30T06:30Z"))
        self.assertTrue(pd.isna(parse_stamp("2026-12-30",self.asof,"Asia/Seoul")))
    def test_source_and_timestamps(self):
        self.assertFalse(valid_source("LIHKG","https://lihkg.com.evil.example/thread/1"))
        p={"url":"https://lihkg.com/thread/123","source":"LIHKG","tickers":["0700.HK"],"title":"騰訊股票","text":"騰訊股票市場討論 positive","published_at":"2026-12-29 15:00","observed_at":self.asof.isoformat()}
        self.assertEqual(len(normalize_page(p,self.asof)),1)
        p["published_at"]="2026-12-01 15:00"
        self.assertEqual(normalize_page(p,self.asof),[])
    def test_forecasts_and_no_leakage(self):
        self.assertEqual(len(self.forecasts),10)
        for frame in [self.base,self.enh,self.same]:
            self.assertFalse(frame.empty)
            self.assertTrue((frame.latest_training_target<frame.cutoff).all())
            self.assertTrue((frame.target_cutoff>frame.cutoff).all())
        self.assertEqual(list(self.enh.ticker),list(self.same.ticker))
        self.assertEqual(list(self.enh.cutoff),list(self.same.cutoff))
    def test_future_post_exclusion(self):
        x=self.features[(self.features.ticker=="0700.HK")&self.features.covered].iloc[0]
        f=self.texts.iloc[[0]].copy()
        f["ticker"]="0700.HK";f["source"]="LIHKG";f["published_at"]=x.cutoff+pd.Timedelta(seconds=1);f["sentiment"]=1
        changed=make_features(self.prices[self.prices.ticker=="0700.HK"],pd.concat([self.texts,f]),self.asof)
        r=changed.loc[changed.cutoff==x.cutoff].iloc[0]
        self.assertEqual(r.social_a,x.social_a);self.assertEqual(r.log_mentions_a,x.log_mentions_a)
    def test_demo_sentiment_validation(self):
        self.assertGreaterEqual(self.metrics["sentiment_model"]["test_sessions"],2)
        self.assertTrue((self.forecasts.position=="No live position").all())
if __name__=="__main__":unittest.main()
