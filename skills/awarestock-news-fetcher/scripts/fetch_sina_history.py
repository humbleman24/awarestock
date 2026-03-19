import argparse
import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import re

def fetch_sina_stock_news(code: str, pages: int = 5):
    """
    抓取新浪财经个股历史新闻 (鲁棒版：支持多选择器与容错解析)
    """
    symbol = code.lower()
    if not (symbol.startswith("sh") or symbol.startswith("sz")):
        symbol = ("sh" if code.startswith("6") else "sz") + code
            
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "http://finance.sina.com.cn/"
    }
    all_news = []
    
    for page in range(1, pages + 1):
        print(f"Fetching Sina news for {symbol}, Page {page}...")
        url = f"http://vip.stock.finance.sina.com.cn/corp/view/vCB_AllNewsStock.php?symbol={symbol}&Page={page}"
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            # 新浪老页面固定使用 GBK
            resp.encoding = "gbk" 
            soup = BeautifulSoup(resp.text, "html.parser")
            
            # --- Robust Selector Selection ---
            # 兼容可能的多种 DOM 包装容器
            news_container = None
            for cls in ["datelist", "list01", "news_list", "list_001"]:
                container = soup.find("div", class_=cls)
                if container:
                    news_container = container
                    break
            
            if not news_container:
                # 最后的兜底方案：尝试在特定 ID 下寻找，或直接在 content 区域寻找 ul/li
                news_container = soup.find("div", id="content") or soup
            
            # 提取所有包含链接的 <a> 标签
            links = news_container.find_all("a")
            if not links:
                print(f"[WARN] Page {page} has no link items. Selector may be broken.")
                break
                
            for link in links:
                title = link.get_text(strip=True)
                href = link.get("href")
                if not href or "javascript" in href:
                    continue
                
                # 时间提取策略：尝试查找相邻的 span 或文本中的括号
                date_text = ""
                # 方案 A: 查找下一个同级节点的括号内容
                sibling = link.next_sibling
                while sibling:
                    text_content = str(sibling).strip()
                    date_match = re.search(r"\((\d{4}-\d{2}-\d{2}.*?)\)", text_content)
                    if date_match:
                        date_text = date_match.group(1)
                        break
                    # 如果下一个节点是 <span> 或其他元素，也检查其内容
                    if hasattr(sibling, "get_text"):
                        date_match = re.search(r"\d{4}-\d{2}-\d{2}", sibling.get_text())
                        if date_match:
                            date_text = date_match.group(0)
                            break
                    sibling = sibling.next_sibling

                all_news.append({
                    "ts_code": code,
                    "title": title,
                    "event_date": date_text,
                    "url": href if href.startswith("http") else "http:" + href,
                    "source": "sina"
                })
            
            time.sleep(2.0)
        except Exception as e:
            print(f"[ERROR] Sina fetch fail on page {page}: {e}")
            break
            
    return pd.DataFrame(all_news)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, required=True, help="Stock code e.g. 600519")
    parser.add_argument("--pages", type=int, default=5, help="Number of pages to fetch")
    args = parser.parse_args()
    
    df = fetch_sina_stock_news(args.code, args.pages)
    if not df.empty:
        filename = f"news_sina_{args.code}.csv"
        df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"Success: Saved {len(df)} news items to {filename}")
    else:
        print("Done: No records found. Sina DOM may have changed.")
