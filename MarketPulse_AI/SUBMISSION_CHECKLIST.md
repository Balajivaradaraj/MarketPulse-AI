# CrowdWisdomTrading submission checklist

Email recipient: gilad@crowdwisdomtrading.com

The assignment requires email submission even if it was uploaded on Internshala.

## Before sending
- [ ] Run demo and unit tests.
- [ ] Run with real APIFY_TOKEN and EXA_API_KEY. Confirm all five assets per market.
- [ ] Inspect live coverage.csv: both expected social sources for EACH stock; news present.
- [ ] Verify published UTC timestamps and actual public post URLs; review missing engagement.
- [ ] Confirm live forecasts.csv and matched out-of-sample validation. If incomplete, fix public seeds/selectors or honestly disclose the missing coverage. Do not submit synthetic results as live research.
- [ ] Inspect dashboard.html in browser, validate filter and stock selection.
- [ ] Create GitHub repository and push project. Keep .env and output/live private.
- [ ] Include only reproducible, privacy-reviewed live outputs in private email attachments (dashboard, manifest, audit, ranking, coverage, price/social backtests, optionally prices and redacted scored texts).
- [ ] Use dedicated API keys with limited account permissions/usage where supported; do not send your general account login/password.
- [ ] Share dedicated credentials privately using a secure method agreed with recruiter. Do not commit secrets. Revoke after evaluation.
- [ ] Email deliverables, including credentials or secure access to them. Internshala alone is not enough.

## Push to GitHub (after creating an empty repository)
From the project folder:
```bash
git init
git add .
git status
git diff --cached --stat
git commit -m "Build MarketPulse AI sentiment forecasting agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/MarketPulse-AI.git
git push -u origin main
```
Check that .env, private_credentials.txt and output/live/ are NOT staged. Verify the repo can be accessed by the reviewer. If private, invite them using their GitHub identity.

## Actor IDs
- apify/google-search-scraper
- apify/web-scraper

## Email draft (only after completing the live run)
Subject: AI Agents Developer Internship Assessment – Balaji V.

Hi Gilad,

Please find my submission for the MarketPulse AI sentiment and stock price prediction assessment. The project covers five Hong Kong and five South Korean stocks, Apify-based public social data collection, Exa news, multilingual sentiment analysis, next-session price prediction and walk-forward validation.

Repository: [GitHub link]
Attachments: [live dashboard and validation/coverage files]

Apify Actors: apify/google-search-scraper, apify/web-scraper
API credentials: [private delivery details or agreed secure access]

The README includes setup and reproduction instructions. [Disclose any remaining data coverage or validation limitations.]

Thank you for the opportunity.

Regards,
Balaji V.
