# AwareStock 个股历史新闻抓取器 (FinNLP 增强版)

本工具集成并扩展了 [AI4Finance FinNLP](https://github.com/AI4Finance-Foundation/FinNLP) 的新闻采集体系，专门用于 A 股个股深度历史新闻回溯。

## 1. 核心架构：双轨并行

- **原生脚本**: `fetch_em_history.py` 等，作为零依赖的轻量方案。
- **FinNLP 引擎**: 依托 FinNLP 仓库，通过 Git 克隆本地调用的方式，提供更全的媒体覆盖。

## 2. 覆盖媒体源 (依托 FinNLP)

| 类名 | 媒体源 | 稳定性 |
| :--- | :--- | :--- |
| `Eastmoney_Streaming` | 东方财富 | 极高 |
| `Sina_Streaming` | 新浪财经 | 高 |
| `Yicai_Streaming` | 第一财经 | 高 |
| `Jiemian_Streaming` | 界面新闻 | 中 |
| `10jqka_Streaming` | 同花顺 | 中 |
| `Cls_Streaming` | 财联社 | 高 |
| `Wallstreetcn_Streaming` | 华尔街见闻 | 中 |

## 3. 安装与配置 (Git 引用模式)

本 Skill 建议将 FinNLP 作为子模块或第三方依赖克隆到本地，以确保获取最新的解析类。

```bash
# 在项目根目录下执行
mkdir -p third_party
git clone https://github.com/AI4Finance-Foundation/FinNLP.git third_party/FinNLP
pip install pandas requests beautifulsoup4 lxml
```

## 4. 统一调用脚本

### 使用 FinNLP 引擎一键抓取 (推荐)
```bash
python skills/awarestock-news-fetcher/scripts/fetch_all_finnlp.py --code 600519 --pages 5
```

## 5. 维护与校验

- **代码同步**: 若媒体接口失效，建议先 `git pull` 更新 `third_party/FinNLP`。
- **数据对齐**: 本 Skill 提供的脚本已自动将 FinNLP 的字段名（如 `creationDate`）对齐到项目的 `event_date`。
