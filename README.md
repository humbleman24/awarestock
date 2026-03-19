# AwareStock

基于 Tushare 的 A 股事件驱动看板，产品交互参考 PokieTicker。

## 设计文档协作
- Gemini 设计：`design_gemini.md`
- Codex 工程设计：`design_codex.md`
- 数据设计与样本池：`docs/data_design.md`
- 操作记录（强制追加）：`docs/ops_log.md`

当前实施以 `design_codex.md` 中的数据库字段与 API 契约为准。

## 当前阶段
- 先跑通日终批处理版本（不做高频）
- 先完成本地数据库、后端接口、基础看板
- sentiment 等模型能力后续接入

## 目录
- `backend/`: FastAPI 服务
- `frontend/`: React 前端
- `scripts/`: ETL 与时间线构建脚本
- `sql/`: 建表与索引
- `data/`: 本地数据库文件
- `docs/`: 协作文档与操作记录
