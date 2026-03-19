import argparse
import pandas as pd
import sys

def fetch_with_finnlp(code: str, pages: int = 5):
    """
    使用 FinNLP 官方库获取第一财经个股新闻 (作为备份方案)
    """
    try:
        from finnlp.data_sources.news.yicai_streaming import Yicai_Streaming
    except ImportError:
        print("[ERROR] FinNLP library not found.")
        print("Please install it via: pip install finnlp")
        return pd.DataFrame()

    print(f"Using FinNLP to fetch Yicai news for {code}...")
    
    # 初始化 FinNLP 抓取器
    downloader = Yicai_Streaming()
    
    # FinNLP 的 download_streaming_search 方法执行抓取
    # rounds 参数对应页数
    try:
        downloader.download_streaming_search(keyword=code, rounds=pages)
        df = downloader.dataframe
        
        if df.empty:
            return df
            
        # FinNLP 的原始字段名通常包括: title, author, creationDate, desc, url, source, tags
        # 我们可以进行简单的重命名以对齐我们的数据库格式
        column_map = {
            "title": "title",
            "creationDate": "event_date",
            "author": "author",
            "desc": "summary",
            "url": "url"
        }
        df = df.rename(columns=column_map)
        
        # 补全 URL
        df['url'] = df['url'].apply(lambda x: "https://www.yicai.com" + x if x and not x.startswith("http") else x)
        df['ts_code'] = code
        df['source'] = 'yicai_finnlp'
        
        return df
    except Exception as e:
        print(f"[ERROR] FinNLP execution failed: {e}")
        return pd.DataFrame()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, required=True, help="Stock code e.g. 600519")
    parser.add_argument("--pages", type=int, default=5, help="Number of pages (rounds)")
    args = parser.parse_args()
    
    result_df = fetch_with_finnlp(args.code, args.pages)
    
    if not result_df.empty:
        filename = f"news_yicai_finnlp_{args.code}.csv"
        result_df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"Success: Saved {len(result_df)} news items using FinNLP to {filename}")
    else:
        print("Done: No data retrieved or FinNLP not configured.")
