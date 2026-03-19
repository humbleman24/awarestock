import argparse
import os
import sys
import pandas as pd
import time
from pathlib import Path

# --- 动态加载 FinNLP 引擎 ---
# 假设 FinNLP 被克隆在项目根目录下的 third_party/FinNLP
ROOT = Path(__file__).resolve().parents[3] # 溯源到项目根目录
FINNLP_PATH = ROOT / "third_party" / "FinNLP"

if FINNLP_PATH.exists():
    sys.path.append(str(FINNLP_PATH))
    print(f"[INFO] Successfully attached FinNLP engine from {FINNLP_PATH}")
else:
    print(f"[WARN] FinNLP engine NOT found at {FINNLP_PATH}.")
    print("Please run: git clone https://github.com/AI4Finance-Foundation/FinNLP.git third_party/FinNLP")

def fetch_all_sources(code: str, pages: int = 5):
    """
    通过调用 FinNLP 的多个 Streaming 类实现多源联合抓取
    """
    try:
        from finnlp.data_sources.news.eastmoney_streaming import Eastmoney_Streaming
        from finnlp.data_sources.news.sina_streaming import Sina_Streaming
        from finnlp.data_sources.news.yicai_streaming import Yicai_Streaming
        from finnlp.data_sources.news.jiemian_streaming import Jiemian_Streaming
        from finnlp.data_sources.news._10jqka_streaming import _10jqka_Streaming
        from finnlp.data_sources.news.wallstreetcn_streaming import Wallstreetcn_Streaming
        from finnlp.data_sources.news.cls_streaming import Cls_Streaming
    except ImportError as e:
        print(f"[ERROR] Fail to import FinNLP modules: {e}")
        return pd.DataFrame()

    # 实例化所有可用的抓取器
    sources = {
        "eastmoney": Eastmoney_Streaming(),
        "sina": Sina_Streaming(),
        "yicai": Yicai_Streaming(),
        "jiemian": Jiemian_Streaming(),
        "10jqka": _10jqka_Streaming(),
        "wallstreetcn": Wallstreetcn_Streaming(),
        "cls": Cls_Streaming()
    }
    
    all_dfs = []
    
    for name, downloader in sources.items():
        print(f"--- Fetching {name.upper()} for {code} (Pages: {pages}) ---")
        try:
            # FinNLP 的统一调用接口 (download_streaming_search)
            # 注意: 不同版本的 FinNLP 类方法名可能略有差异，通常是 download_streaming_search
            downloader.download_streaming_search(keyword=code, rounds=pages)
            df = downloader.dataframe
            
            if not df.empty:
                # 统一字段名对齐
                col_map = {
                    "creationDate": "event_date",
                    "pubDate": "event_date",
                    "desc": "summary",
                    "NewsTitle": "title", # 部分 FinNLP 类返回原名
                    "NewsContent": "summary"
                }
                df = df.rename(columns=col_map)
                df['source'] = name
                df['ts_code'] = code
                # 补全 URL (若为相对路径)
                if 'url' in df.columns:
                    base_urls = {
                        "yicai": "https://www.yicai.com",
                        "jiemian": "https://www.jiemian.com",
                        "sina": "http:",
                    }
                    if name in base_urls:
                        df['url'] = df['url'].apply(lambda x: base_urls[name] + str(x) if x and not str(x).startswith("http") else x)
                
                all_dfs.append(df)
                print(f"[OK] Fetched {len(df)} records from {name}")
            else:
                print(f"[INFO] No records from {name}")
            
            time.sleep(2.0) # 尊重反爬频率
        except Exception as e:
            print(f"[ERROR] Fail to fetch {name}: {e}")
            continue
            
    if all_dfs:
        final_df = pd.concat(all_dfs, ignore_index=True)
        return final_df
    return pd.DataFrame()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, required=True, help="Stock code e.g. 600519")
    parser.add_argument("--pages", type=int, default=5, help="Number of pages/rounds")
    args = parser.parse_args()
    
    result = fetch_all_sources(args.code, args.pages)
    
    if not result.empty:
        filename = f"news_full_finnlp_{args.code}.csv"
        result.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"\n[FINAL SUCCESS] Saved {len(result)} records across all sources to {filename}")
    else:
        print("\n[DONE] No news found across all 7 sources.")
