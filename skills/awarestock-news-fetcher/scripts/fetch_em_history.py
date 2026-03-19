import argparse
import requests
import pandas as pd
import time

def fetch_em_stock_news(code: str, pages: int = 5):
    """
    抓取东方财富个股历史新闻 (基于搜索 API)
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    all_news = []
    
    for page in range(1, pages + 1):
        print(f"Fetching EM news for {code}, Page {page}...")
        # 东方财富搜索 API URL
        url = f"https://searchapi.eastmoney.com/api/Info/Search?pageindex={page}&pagesize=20&keyword={code}&type=3"
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            data = resp.json()
            items = data.get("Data", [])
            if not items:
                break
            for item in items:
                all_news.append({
                    "ts_code": code,
                    "title": item.get("Title"),
                    "event_date": item.get("ShowTime"),
                    "source": item.get("Source"),
                    "url": item.get("Url"),
                    "content": item.get("Content")
                })
            time.sleep(1) # 频率限制
        except Exception as e:
            print(f"Error on page {page}: {e}")
            break
            
    return pd.DataFrame(all_news)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, required=True, help="Stock code e.g. 600519")
    parser.add_argument("--pages", type=int, default=5, help="Number of pages to fetch")
    args = parser.parse_args()
    
    df = fetch_em_stock_news(args.code, args.pages)
    if not df.empty:
        filename = f"news_em_{args.code}.csv"
        df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"Saved {len(df)} news items to {filename}")
    else:
        print("No news found.")
