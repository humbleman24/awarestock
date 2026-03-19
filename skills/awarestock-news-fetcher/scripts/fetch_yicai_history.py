import argparse
import requests
import pandas as pd
import time

def fetch_yicai_stock_news(code: str, pages: int = 5):
    """
    抓取第一财经个股历史新闻 (同步 FinNLP 最佳实践)
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.yicai.com/search"
    }
    all_news = []
    
    for page in range(1, pages + 1):
        print(f"Downloading Yicai ... Page {page}")
        # 参考 FinNLP 增加 type=0 参数
        url = f"https://www.yicai.com/api/ajax/getsearchlist?keys={code}&page={page}&pagesize=20&type=0"
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            
            # 数据兼容性处理
            items = []
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get("data") or data.get("Data") or []
            
            if not items:
                break
                
            for item in items:
                # 补全 FinNLP 建议的更多维度字段
                title = item.get("NewsTitle") or item.get("title")
                date = item.get("CreationDate") or item.get("pubDate")
                author = item.get("NewsAuthor") or item.get("author") or ""
                summary = item.get("NewsContent") or item.get("desc") or "" # 摘要
                url_path = item.get("url") or item.get("NewsUrl") or ""
                
                if not title:
                    continue
                    
                all_news.append({
                    "ts_code": code,
                    "title": title,
                    "event_date": date,
                    "author": author,
                    "summary": summary,
                    "url": "https://www.yicai.com" + url_path if url_path and not url_path.startswith("http") else url_path,
                    "source": "yicai"
                })
            
            time.sleep(1.0) # FinNLP 也是按 page 步进
        except Exception as e:
            print(f"[ERROR] Fail on page {page}: {e}")
            break
            
    return pd.DataFrame(all_news)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, required=True, help="Stock code e.g. 600519")
    parser.add_argument("--pages", type=int, default=5, help="Number of pages to fetch")
    args = parser.parse_args()
    
    df = fetch_yicai_stock_news(args.code, args.pages)
    if not df.empty:
        filename = f"news_yicai_{args.code}.csv"
        df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"Success: Saved {len(df)} news items to {filename}")
    else:
        print("Done: No records found.")
