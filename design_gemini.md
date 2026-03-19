# AwareStock Project Design Document (design_gemini.md)

## 1. Project Overview
**AwareStock** is an event-driven stock analysis dashboard inspired by [PokieTicker](https://github.com/owengetinfo-design/PokieTicker), specifically adapted for the **A-share market**. It integrates stock price movements with corporate events (Announcements, News, Top Lists) and broader market/sector trends, using **Tushare (2100 pts)** as the primary data source.

---

## 2. Core Architecture
- **Frontend**: React + TypeScript + Vite + Tailwind CSS.
- **Backend**: FastAPI (Python).
- **Database**: **SQLite** (`data/awarestock.db`). 
  - *Decision*: SQLite is used for its local zero-config nature, performance for million-level rows, and seamless collaboration between agents (Gemini & Codex).
- **Fact Source**: Tushare Pro (2100 Points).

---

## 3. Financial Narrative Layers
1. **Macro Backdrop**: Broad market indices and Northbound funds.
2. **Sector Mainline**: Focuses on **SW Industry (Shenwan)** rotation and sector relative strength (AI, Semiconductors, New Energy, Power/Energy, etc.).
3. **Core Targets**: V1 focuses on a curated list of ~40 A-share leaders (Refer to `docs/data_design.md`).
4. **Event Catalysts**: Announcements, Top Lists, and Research Reports.

---

## 4. Hybrid Event Classification & Sentiment
To avoid excessive LLM costs while maintaining high-quality analysis:
- **Level 1 (Structural)**: Automated tagging during ETL based on Tushare keywords (e.g., Performance, M&A).
- **Level 2 (Semantic)**: LLM analysis (via provided API) to generate `sentiment_score` (-1 to 1) and "Narrative Summaries".
- **Level 3 (Correlation)**: Connecting the event to the next-day price movement for "Reasoning".

---

## 5. Agent Collaboration (Gemini & Codex Contract)
- **Codex**: Responsible for the **ETL Pipeline**, **Database Schema**, and **Backend API** implementation based on `design_codex.md`.
- **Gemini**: Responsible for **Narrative Logic**, **Scoring Algorithms**, and **UI/UX Narrative Design**.
- **Shared Standard**: All data fields must follow the definitions in `design_codex.md`.

---

## 6. Key Implementation Constraints
- **Daily Frequency**: Focus on daily closing data and EOD batch processing for V1.
- **Data Persistence**: Full historical data (last 2 years) for the target 40 stocks must be stored locally.
- **Storytelling UI**: The K-line chart must allow users to see "Why it moved" by clicking on event markers.
