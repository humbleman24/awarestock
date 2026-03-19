# AwareStock Design (Codex)

## 1. 目标与协作边界

### 1.1 当前目标
- 先跑通可用产品，不做高频盘中流式系统。
- 复刻 PokieTicker 的核心体验：`K线 + 事件点 + 右侧事件解释`。
- 全量数据落地本地数据库（SQLite）。
- 覆盖三层：个股、板块、大盘。

### 1.2 本阶段明确不做
- 不做高频行情（`rt_min`/秒级推送）
- 不做 sentiment 模型推理（后续接你提供的 API）
- 不做实时多用户权限

### 1.3 Gemini/Codex 协作契约
- Gemini 文档：`design_gemini.md`（策略与叙事逻辑）
- Codex 文档：`design_codex.md`（工程接口与数据契约）
- 实施前以本文件的 **DB 字段与 API 契约** 为统一标准。
- 任何接口改动必须同步两份文档的“变更记录”。

---

## 2. 产品展示与页面流程（Project Showcase）

### 2.1 页面结构
1. `个股页 StockBoard`
- 左：日K图（OHLC）
- 图上：事件点（公告/研报/新闻/涨跌停/资金异动）
- 右：事件列表与分类筛选
- 下：估值与资金流小组件

2. `板块页 SectorBoard`
- 申万行业涨跌排行
- 板块强弱（相对大盘）
- 板块下代表个股联动

3. `大盘页 MarketBoard`
- 主要指数（上证、深成、创业板）
- 宽度指标（涨跌停数量、炸板率、资金净流）
- 市场状态标签（规则引擎）

### 2.2 用户交互流程
1. 搜索股票（名称/代码）
2. 拉取日K + 时间线事件
3. 点击任意交易日蜡烛，右侧同步该日事件
4. 切换“事件类型筛选”观察不同驱动
5. 跳转板块页查看所属申万行业强弱
6. 切到大盘页确认市场环境是否支持该个股走势

---

## 3. 数据源取舍（Tushare）

### 3.1 必选数据（V1）
- `stock_basic`：股票维表
- `trade_cal`：交易日历
- `daily`：个股日线
- `daily_basic`：估值/换手
- `moneyflow`：资金流向
- `anns_d`：公司公告
- `research_report`：券商研报
- `news`：财经快讯
- `limit_list_d`：涨跌停/炸板
- `sw_daily`：申万行业日线
- `index_dailybasic`：大盘指数指标

### 3.2 暂缓数据
- `rt_k`、`rt_idx_k`、`rt_min`：统一放到 V2

理由：你要求“先跑起来”，收盘后批处理最稳，工程复杂度最低。

---

## 4. 数据库详细设计（SQLite）

数据库文件：`data/awarestock.db`

### 4.1 维表

#### `dim_stock`
- `ts_code` TEXT PK
- `symbol` TEXT
- `name` TEXT
- `exchange` TEXT
- `market` TEXT
- `industry` TEXT
- `list_status` TEXT
- `list_date` TEXT
- `delist_date` TEXT
- `is_hs` TEXT
- `updated_at` TEXT

#### `dim_trade_cal`
- `exchange` TEXT
- `cal_date` TEXT
- `is_open` TEXT
- `pretrade_date` TEXT
- PK(`exchange`, `cal_date`)

#### `dim_sw_sector`
- `sw_code` TEXT PK
- `sw_name` TEXT
- `level` TEXT
- `parent_code` TEXT
- `updated_at` TEXT

说明：`dim_sw_sector` 作为申万行业统一字典，采用 `SW2021 + SW2014 + fact_sw_daily历史补集` 的并集口径，保证 `fact_sw_daily` 中出现的 `sw_code` 全部可在维表命中。

#### `bridge_stock_sw`
- `ts_code` TEXT
- `sw_code` TEXT
- `sw_name` TEXT
- `level` TEXT
- `in_date` TEXT
- `out_date` TEXT
- `is_new` TEXT
- `source` TEXT DEFAULT `index_member`
- `updated_at` TEXT
- PK(`ts_code`, `sw_code`, `in_date`)

说明：该桥接表用于建立“个股-行业”映射，允许先落行业关系、后补个股行情；即便某股票尚未拉取 `fact_stock_daily`，桥接表也可独立存在，不阻塞后续补数。

### 4.2 个股事实表

#### `fact_stock_daily`
- `ts_code` TEXT
- `trade_date` TEXT
- `open` REAL
- `high` REAL
- `low` REAL
- `close` REAL
- `pre_close` REAL
- `change` REAL
- `pct_chg` REAL
- `vol` REAL
- `amount` REAL
- PK(`ts_code`, `trade_date`)

#### `fact_stock_daily_basic`
- `ts_code` TEXT
- `trade_date` TEXT
- `turnover_rate` REAL
- `turnover_rate_f` REAL
- `volume_ratio` REAL
- `pe` REAL
- `pe_ttm` REAL
- `pb` REAL
- `ps` REAL
- `ps_ttm` REAL
- `dv_ratio` REAL
- `dv_ttm` REAL
- `total_share` REAL
- `float_share` REAL
- `free_share` REAL
- `total_mv` REAL
- `circ_mv` REAL
- PK(`ts_code`, `trade_date`)

#### `fact_stock_moneyflow`
- `ts_code` TEXT
- `trade_date` TEXT
- `buy_sm_amount` REAL
- `sell_sm_amount` REAL
- `buy_md_amount` REAL
- `sell_md_amount` REAL
- `buy_lg_amount` REAL
- `sell_lg_amount` REAL
- `buy_elg_amount` REAL
- `sell_elg_amount` REAL
- `net_mf_amount` REAL
- PK(`ts_code`, `trade_date`)

### 4.3 事件事实表

#### `fact_event_announcement`
- `event_id` INTEGER PK AUTOINCREMENT
- `ts_code` TEXT
- `event_date` TEXT
- `title` TEXT
- `url` TEXT
- `rec_time` TEXT
- `event_type` TEXT DEFAULT `announcement`

#### `fact_event_report`
- `event_id` INTEGER PK AUTOINCREMENT
- `ts_code` TEXT
- `event_date` TEXT
- `title` TEXT
- `report_type` TEXT
- `inst_csname` TEXT
- `author` TEXT
- `url` TEXT
- `event_type` TEXT DEFAULT `report`

#### `fact_event_news`
- `event_id` INTEGER PK AUTOINCREMENT
- `event_date` TEXT
- `src` TEXT
- `title` TEXT
- `content` TEXT
- `channels` TEXT
- `related_ts_code` TEXT
- `event_type` TEXT DEFAULT `news`

#### `fact_limit_list`
- `ts_code` TEXT
- `trade_date` TEXT
- `name` TEXT
- `limit_type` TEXT
- `pct_chg` REAL
- `turnover_ratio` REAL
- `fd_amount` REAL
- `open_times` INTEGER
- `limit_times` INTEGER
- PK(`ts_code`, `trade_date`, `limit_type`)

#### `fact_event_timeline`
- `timeline_id` INTEGER PK AUTOINCREMENT
- `ts_code` TEXT
- `event_date` TEXT
- `event_type` TEXT
- `event_subtype` TEXT
- `title` TEXT
- `source_table` TEXT
- `source_event_id` TEXT
- `score_rule` REAL
- `payload_json` TEXT

说明：`fact_event_timeline` 是前端打点唯一来源。

### 4.4 板块与大盘事实表

#### `fact_sw_daily`
- `sw_code` TEXT
- `trade_date` TEXT
- `sw_name` TEXT
- `open` REAL
- `high` REAL
- `low` REAL
- `close` REAL
- `change` REAL
- `pct_change` REAL
- `vol` REAL
- `amount` REAL
- `pe` REAL
- `pb` REAL
- `float_mv` REAL
- `total_mv` REAL
- PK(`sw_code`, `trade_date`)

#### `fact_index_daily_basic`
- `index_code` TEXT
- `trade_date` TEXT
- `turnover_rate` REAL
- `turnover_rate_f` REAL
- `pe` REAL
- `pe_ttm` REAL
- `pb` REAL
- `total_mv` REAL
- `float_mv` REAL
- PK(`index_code`, `trade_date`)

### 4.5 任务状态表

#### `etl_job_log`
- `job_id` INTEGER PK AUTOINCREMENT
- `job_name` TEXT
- `start_time` TEXT
- `end_time` TEXT
- `status` TEXT
- `cursor_date` TEXT
- `rows_written` INTEGER
- `error_message` TEXT

---

## 5. API 契约（V1 固定）

统一前缀：`/api/v1`

### 5.1 股票与行情

#### `GET /stocks/search?q=平安`
返回：
```json
[
  {"ts_code":"000001.SZ","name":"平安银行","industry":"银行","market":"主板"}
]
```

#### `GET /stocks/{ts_code}/kline?start=20240101&end=20241231`
返回：
```json
{
  "ts_code":"000001.SZ",
  "items":[{"trade_date":"20241231","open":10.0,"high":10.3,"low":9.8,"close":10.1,"vol":123456.0,"amount":234567.0}]
}
```

#### `GET /stocks/{ts_code}/metrics?start=20240101&end=20241231`
返回：`turnover_rate/pe/pb/total_mv/circ_mv`

#### `GET /stocks/{ts_code}/moneyflow?start=20240101&end=20241231`
返回：`net_mf_amount + 大中小单金额`

### 5.2 事件与时间线

#### `GET /stocks/{ts_code}/timeline?start=20240101&end=20241231&types=announcement,report,news,limit,moneyflow`
返回：
```json
{
  "ts_code":"000001.SZ",
  "items":[
    {
      "event_date":"20241220",
      "event_type":"announcement",
      "title":"关于回购股份的公告",
      "score_rule":0.78,
      "payload":{"url":"https://..."}
    }
  ]
}
```

#### `GET /stocks/{ts_code}/events/{event_date}`
返回：该日全部事件明细（右侧面板）

#### `GET /stocks/{ts_code}/event-categories?start=20240101&end=20241231`
返回：分类计数（政策监管/业绩财报/产业题材/机构观点/资金异动/情绪博弈/其他）

### 5.3 板块与大盘

#### `GET /sectors/sw/leaderboard?trade_date=20241231`
返回：行业涨跌幅排行榜

#### `GET /sectors/sw/{sw_code}/kline?start=20240101&end=20241231`
返回：行业日线

#### `GET /market/indexes?trade_date=20241231`
返回：`000001.SH/399001.SZ/399006.SZ` 指标汇总

#### `GET /market/breadth?trade_date=20241231`
返回：涨跌停统计、炸板率、市场资金净流（由本地聚合）

---

## 6. ETL 流程设计（仅日终批处理）

### 6.1 调度顺序
1. 更新 `trade_cal`
2. 更新 `dim_stock`
3. 更新 `dim_sw_sector` + `bridge_stock_sw`
4. 更新 `fact_stock_daily`
5. 更新 `fact_stock_daily_basic`
6. 更新 `fact_stock_moneyflow`
7. 更新事件：`announcement/report/news/limit_list`
8. 更新 `fact_sw_daily`
9. 更新 `fact_index_daily_basic`
10. 构建 `fact_event_timeline`
11. 写 `etl_job_log`

### 6.2 时间策略
- 每个交易日 `17:30` 执行一次全流程
- 每个任务按 `cursor_date` 增量拉取
- 某任务失败不影响已完成表，次日自动续跑

### 6.3 事件统一规则
- 公告、研报、新闻、涨跌停、资金异动都映射到统一 timeline。
- `score_rule` 先用规则评分（关键词+阈值），后续替换 sentiment API。

---

## 7. 目录与职责拆分

```text
AwareStock/
  design_gemini.md
  design_codex.md
  README.md
  backend/
    app/
      api/
      services/
      repositories/
      schemas/
      jobs/
  frontend/
    src/
      pages/
      components/
      api/
      stores/
  scripts/
    ingest_trade_cal.py
    ingest_stock_basic.py
    ingest_stock_daily.py
    ingest_events.py
    build_timeline.py
  sql/
    init_schema.sql
  data/
    awarestock.db
```

---

## 8. 开发顺序（强约束）

### Sprint 1（必须）
- 完成 DB 建表
- 完成 4 个 ETL：`trade_cal/stock_basic/daily/anns_d`
- 完成 3 个 API：`search/kline/timeline`
- 前端跑通：单股 K 线 + 公告打点

### Sprint 2
- 增加 `daily_basic/moneyflow/research_report/news/limit_list`
- 事件分类过滤 + 当日事件详情

### Sprint 3
- 上线板块页与大盘页（`sw_daily/index_daily_basic`）

---

## 9. 变更记录

- 2026-03-18: 创建 `design_codex.md`，冻结 V1 数据库字段与 API 契约，明确“先不做高频”。
- 2026-03-18: 增加 `bridge_stock_sw`（个股-申万行业桥接表），并将 ETL 顺序纳入行业映射更新步骤。
