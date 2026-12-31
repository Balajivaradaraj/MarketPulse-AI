# MarketPulse AI
**CrowdWisdomTrading — AI agents developer internship assessment**  
Prepared for Balaji V. | Python research pipeline, HKEX + KRX

MarketPulse AI discovers and scrapes public investor discussions via Apify, retrieves recent company news using Exa, applies multilingual sentiment classification, aligns evidence with completed daily market-price bars, trains return-prediction models and generates a standalone interactive report.

## Quick start (macOS / Linux)
Use Python 3.11 or 3.12. Open this folder in VS Code, then use its terminal.

### 1. Try the offline demonstration (no accounts needed)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-demo.txt
python main.py --mode demo
open output/demo/dashboard.html
```

On Windows, activate with `.venv\Scripts\activate`, then open the report in a browser. A committed example is in `output/demo/dashboard.html`.

**Demo data is fully synthetic.** It proves the workflow and UI, not the actual accuracy of this research or real social coverage. Demo price bars use weekdays only, not the exchange holiday calendars.

### 2. Collect and run real data (required before assessment submission)

1. Create a free account at [Apify](https://console.apify.com/) and create a dedicated API token under **Settings → Integrations / API tokens**. Review current actor pricing and free credits.
2. Create an account and a dedicated project key at [Exa](https://dashboard.exa.ai/api-keys). Review your available credits.
3. Install the complete dependencies and copy the example environment file:

```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

Open `.env` locally, paste the two keys into their matching variables, and save. **Never commit this file.** The first live run may download the multilingual model and PyTorch; it may take several minutes and require disk space.

```bash
python main.py --mode live
open output/live/dashboard.html
```

A run can consume API credits and return partial source coverage. The default Apify charge cap applies per actor run where supported, not as a universal guarantee that all costs are capped; review both account limits before use. The program collects only public pages; it does not authenticate to forums or bypass blocked/robots-restricted pages.

If the command exits with status 2, inspect `output/live/coverage.csv` and `output/live/audit.json`. Add public, current post links for under-covered sources in a copy of `seeds.example.json` named `seeds.json` and rerun:

```bash
python main.py --mode live --seeds seeds.json
```

The seed format maps ticker → source → list of direct HTTPS post URLs. Seeds cannot be arbitrary domains or substitute news for social sources. A seed is only included after actual extraction, entity matching, UTC timestamp parsing and the 10-day date filter. Scraper selectors may need adjustment when sites change. For deadline planning, run live data collection early.

### 3. Reproduce the report without paid API calls

```bash
python main.py --mode replay --input output/live --out output/replay
```

Replay uses the saved OHLCV, scored posts and original as-of timestamp; it does not scrape again or re-download the NLP model. API results and market prices change over time.

### 4. Run validation checks

```bash
python -m unittest discover -s tests -v
```

## Assets and collection strategy

| HKEX (HKD) | Social sources | KRX (KRW) | Social sources |
|---|---|---|---|
| 0700.HK Tencent | LIHKG + Moomoo | 005930.KS Samsung Electronics | Naver Finance + Blind |
| 9988.HK Alibaba | LIHKG + Moomoo | 000660.KS SK Hynix | Naver Finance + Blind |
| 1810.HK Xiaomi | LIHKG + Moomoo | 005380.KS Hyundai Motor | Naver Finance + Blind |
| 3690.HK Meituan | LIHKG + Moomoo | 035420.KS NAVER | Naver Finance + Blind |
| 1211.HK BYD | LIHKG + Moomoo | 035720.KS Kakao | Naver Finance + Blind |

- Apify actor IDs: [apify/google-search-scraper](https://apify.com/apify/google-search-scraper) (public post discovery by ticker/cashtag and localized company name + financial keywords), [apify/web-scraper](https://apify.com/apify/web-scraper) (actual public post extraction using a JS page function). Naver direct public discussion-board seeds supplement search discovery.
- Exa: [Search API](https://exa.ai/docs/reference/search) requests publication-date-filtered company news highlights.
- Price bars: Yahoo Finance via yfinance; exchange-calendars provides completed session closing times including holidays/early close schedules.
- NLP: [tabularisai/multilingual-sentiment-analysis](https://huggingface.co/tabularisai/multilingual-sentiment-analysis) supports English, Chinese and Korean. The score is the expected value across five class probabilities (−1, −0.5, 0, +0.5, +1). This is a general sentiment model, not finance-specific or a proven Cantonese colloquial classifier.

## Architecture and execution

```
 Apify discovery -> Apify public pages -------+
                                             |
 Exa published news --------------------------+--> UTC normalization / relevance
                                             |    / duplicate removal
 Yahoo OHLCV -> exchange calendars ----------+              |
                                                            v
                 Multilingual text sentiment -> trailing 36h source features
                                                            |
                 Price features (returns, MA, volatility, RSI, volume, range)
                                                            |
             Purged expanding-window model + matched baselines
                                                            |
            Latest completed bar -> next-trading-session return -> close
                                                            |
                       Interactive report and CSV evidence
```

### Methodology

- Each record retains ticker, source, URL, publication timestamp in UTC, collection timestamp, text, likes/reposts/views/followers when exposed, sentiment and confidence. Missing engagement is blank, not zero. Source dates with no trustworthy clock are rejected; recent explicit month/day/time dates may infer year and use exchange-local timezone. Clearly labeled Korean relative ages are converted to conservative latest-possible publication times and marked approximate. Counts reflect scrape-time snapshots.
- The collection window is the past **10 calendar days**. Each price cutoff is an actual completed session close; the model uses posts published during the previous 36 hours. Records after the cutoff are excluded. The social model requires both exchange social sources **and** Exa news in its feature window. An average of source means is displayed for social sentiment (equal weight to the two sources when both exist). Current report sentiment reflects the full 10-day sample, not just the last model cutoff.
- Prediction target: next observed completed session's close return, \(C_{t+1}/C_t-1\). Forecast price is \(C_t(1+\widehat r_{t+1})\). This forecasts the next trading session, not the next calendar day, intraday price or real-time quote.
- Price features: 1/5/10-day return, 20-day moving-average gap, 10-day realized volatility, high-low range, log volume ratio, RSI and exchange indicator. Split-adjacent rows are excluded from model fitting. Support = trailing 20-session minimum low; resistance = trailing 20-session maximum high.
- Ridge regression with fixed regularization, standardization fitted only on training data. Return-space pooled model lets stocks with different currency/price scales share training examples.
- The latest 40 eligible global UTC session dates are walked forward for price-only validation. The sentiment ablation uses only the fully covered rows in the recent collection period; each test date is held out, and training rows are allowed only if their target timestamp **strictly precedes the earliest test cutoff on that date**. This purges overlapping labels across both exchanges.
- Compare (1) zero-return persistence, (2) price-only ridge, (3) price + sentiment ridge, and (4) price-only ridge on EXACTLY the same covered train/test rows as (3). Report return MAE / RMSE and sign agreement; no currency mixing in error calculation. With fewer than two evaluated sentiment dates, report *insufficient evidence*, not a fabricated performance metric.
- If recent two-source + news coverage or validated training is insufficient, prediction is explicitly labeled **price-only fallback**. No live positions/orders; position is shown as "No live position". UP / DOWN / FLAT uses predicted return threshold ±0.1%, not a trading recommendation.

### Limits and next steps

A one-off retrospective 10-day crawl cannot establish a true point-in-time dataset: posts may have been edited or removed, search results may miss messages, and timestamp/engagement fields can be unavailable. Engagement snapshots are excluded from all predictive features to avoid leaking future attention. News highlights may have later edits as well. The reported social backtest is exploratory publication-time-aligned evaluation, not a rigorous proof of real-time performance. To establish that, schedule daily immutable collection snapshots, train on a longer history, and keep a final forward holdout. Price data may be delayed or revised; use exchange-authorized data for production.

The current workspace has verified the **synthetic/offline** path and tests. Live API access requires the candidate’s credentials and public-source availability. The initial scraper selectors are best-effort and may miss actual post text/date; the application does not fake coverage or claim that all ten assets have real-source coverage until a live run confirms it. If sourced posts are insufficient, adjust public seeds/selectors and collect longer snapshots to obtain a credible sentiment validation.

## Deliverables

| Output | Purpose |
|---|---|
| `output/<mode>/dashboard.html` | Visual rankings, per-asset history, forecasts, sources and validation |
| `ranking.csv`, `forecasts.csv` | Current / predicted price, direction, position, support / resistance |
| `coverage.csv`, `audit.json`, `manifest.json` | Source availability, actor IDs/run IDs, collection issues, completion status |
| `sentiment.csv`, `prices.csv`, `features.csv` | UTC-aligned input and model data |
| `backtest_price.csv`, `backtest_sentiment.csv`, `backtest_matched_price.csv` | Purged held-out predictions with train cutoff |
| `report.json` | Structured version of the dashboard |
| `raw_posts.json`, `apify_pages.json` | Local collection evidence; review privacy/terms before redistribution |

For submission send your GitHub repository URL, live report and result files (review public-content redistribution), actor IDs, and **dedicated free-project keys in a separate private credential delivery**, never in repository, public report, screenshots, recordings or logs.

See SUBMISSION_CHECKLIST.md for the email instructions.
