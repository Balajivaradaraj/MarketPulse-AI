from dataclasses import dataclass

@dataclass(frozen=True)
class Asset:
    ticker: str
    name: str
    exchange: str
    code: str
    local: str
    currency: str
    timezone: str
    calendar: str
    sources: tuple[str, str]

HK = ("LIHKG", "Moomoo")
KR = ("Naver Finance", "Blind")
ASSETS = [
    Asset("0700.HK", "Tencent", "HKEX", "00700", "騰訊 腾讯", "HKD", "Asia/Hong_Kong", "XHKG", HK),
    Asset("9988.HK", "Alibaba", "HKEX", "09988", "阿里巴巴", "HKD", "Asia/Hong_Kong", "XHKG", HK),
    Asset("1810.HK", "Xiaomi", "HKEX", "01810", "小米", "HKD", "Asia/Hong_Kong", "XHKG", HK),
    Asset("3690.HK", "Meituan", "HKEX", "03690", "美團 美团", "HKD", "Asia/Hong_Kong", "XHKG", HK),
    Asset("1211.HK", "BYD", "HKEX", "01211", "比亞迪 比亚迪", "HKD", "Asia/Hong_Kong", "XHKG", HK),
    Asset("005930.KS", "Samsung Electronics", "KRX", "005930", "삼성전자", "KRW", "Asia/Seoul", "XKRX", KR),
    Asset("000660.KS", "SK Hynix", "KRX", "000660", "SK하이닉스 하이닉스", "KRW", "Asia/Seoul", "XKRX", KR),
    Asset("005380.KS", "Hyundai Motor", "KRX", "005380", "현대차 현대자동차", "KRW", "Asia/Seoul", "XKRX", KR),
    Asset("035420.KS", "NAVER", "KRX", "035420", "네이버", "KRW", "Asia/Seoul", "XKRX", KR),
    Asset("035720.KS", "Kakao", "KRX", "035720", "카카오", "KRW", "Asia/Seoul", "XKRX", KR),
]
BY_TICKER = {a.ticker: a for a in ASSETS}
DOMAINS = {"LIHKG": "lihkg.com/thread/", "Moomoo": "moomoo.com/community/feed/",
           "Naver Finance": "finance.naver.com/item/board_read.naver", "Blind": "teamblind.com/kr/post/"}
SEARCH_ACTOR = "apify/google-search-scraper"
PAGE_ACTOR = "apify/web-scraper"
SENTIMENT_MODEL = "tabularisai/multilingual-sentiment-analysis"
SOCIAL_DAYS = 10
TEXT_FIELDS = ["ticker", "source", "kind", "published_at", "observed_at", "text", "url", "timestamp_precision",
               "likes", "reposts", "views", "followers", "sentiment", "confidence"]
