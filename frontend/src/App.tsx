import { useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  Activity,
  ArrowUpRight,
  CandlestickChart,
  Landmark,
  Newspaper,
  Radar,
  Search,
  Sparkles,
  TrendingUp,
} from 'lucide-react';

import { StockChart } from './components/StockChart';

type AppStatus = 'connecting' | 'connected' | 'error';

type StockSearchItem = {
  ts_code: string;
  symbol: string;
  name: string;
  industry: string | null;
  market: string | null;
};

type KlineItem = {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  vol: number;
  amount: number;
};

type TimelineItem = {
  event_date: string;
  event_type: string;
  event_subtype: string | null;
  title: string | null;
  score_rule: number | null;
};

type KlineResponse = {
  ts_code: string;
  items: KlineItem[];
};

type TimelineResponse = {
  ts_code: string;
  items: TimelineItem[];
};

type FeaturedStock = {
  code: string;
  name: string;
  market: string;
  industry: string;
  tone: string;
};

const featuredStocks: FeaturedStock[] = [
  { code: '000001.SZ', name: '平安银行', market: 'SZSE', industry: '银行', tone: '零售金融' },
  { code: '600519.SH', name: '贵州茅台', market: 'SSE', industry: '白酒', tone: '消费龙头' },
  { code: '300750.SZ', name: '宁德时代', market: 'SZSE', industry: '电池', tone: '新能源核心' },
  { code: '300059.SZ', name: '东方财富', market: 'SZSE', industry: '金融科技', tone: '交易情绪风向' },
];

const isYYYYMMDD = (value: string) => /^\d{8}$/.test(value);

const formatTradeDate = (value: string) =>
  isYYYYMMDD(value) ? `${value.slice(0, 4)}-${value.slice(4, 6)}-${value.slice(6, 8)}` : '--';

const formatAmount = (value: number) => {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)} 亿`;
  if (value >= 10000) return `${(value / 10000).toFixed(1)} 万`;
  return value.toFixed(0);
};

function App() {
  const [tsCode, setTsCode] = useState('000001.SZ');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<StockSearchItem[]>([]);
  const [selectedStock, setSelectedStock] = useState<StockSearchItem | null>(null);
  const [timelineItems, setTimelineItems] = useState<TimelineItem[]>([]);
  const [klineItems, setKlineItems] = useState<KlineItem[]>([]);
  const [status, setStatus] = useState<AppStatus>('connecting');

  useEffect(() => {
    const boot = async () => {
      try {
        const result = await axios.get<StockSearchItem[]>('/api/v1/stocks/search', {
          params: { q: '000001' },
        });
        setSelectedStock(result.data.find((item) => item.ts_code === '000001.SZ') ?? result.data[0] ?? null);
        setStatus('connected');
      } catch (error) {
        console.error('Backend unreachable:', error);
        setStatus('error');
      }
    };

    void boot();
  }, []);

  useEffect(() => {
    const fetchBoardData = async () => {
      try {
        const [profileRes, klineRes, timelineRes] = await Promise.all([
          axios.get<StockSearchItem[]>('/api/v1/stocks/search', {
            params: { q: tsCode.split('.')[0] },
          }),
          axios.get<KlineResponse>(`/api/v1/stocks/${tsCode}/kline`),
          axios.get<TimelineResponse>(`/api/v1/stocks/${tsCode}/timeline`),
        ]);

        const exactProfile = profileRes.data.find((item) => item.ts_code === tsCode) ?? null;
        const featuredFallback = featuredStocks.find((item) => item.code === tsCode) ?? null;

        setSelectedStock(
          exactProfile ??
            (featuredFallback
              ? {
                  ts_code: featuredFallback.code,
                  symbol: featuredFallback.code.split('.')[0],
                  name: featuredFallback.name,
                  market: featuredFallback.market,
                  industry: featuredFallback.industry,
                }
              : null),
        );
        setKlineItems(klineRes.data.items.filter((item) => isYYYYMMDD(item.trade_date)));
        setTimelineItems(timelineRes.data.items.filter((item) => isYYYYMMDD(item.event_date)));
      } catch (error) {
        console.error('Failed to fetch board data:', error);
        setStatus('error');
      }
    };

    void fetchBoardData();
  }, [tsCode]);

  const handleSearch = async (value: string) => {
    setSearchQuery(value);
    if (!value.trim()) {
      setSearchResults([]);
      return;
    }

    try {
      const response = await axios.get<StockSearchItem[]>('/api/v1/stocks/search', {
        params: { q: value },
      });
      setSearchResults(response.data);
    } catch (error) {
      console.error('Search failed:', error);
      setStatus('error');
    }
  };

  const latestBar = klineItems[klineItems.length - 1];
  const firstBar = klineItems[0];
  const latestEvent = timelineItems[timelineItems.length - 1];

  const stats = useMemo(() => {
    if (!latestBar || !firstBar) {
      return {
        latestClose: '--',
        change: '--',
        range: '--',
        turnover: '--',
      };
    }

    const diff = latestBar.close - firstBar.close;
    const pct = firstBar.close ? (diff / firstBar.close) * 100 : 0;

    return {
      latestClose: latestBar.close.toFixed(2),
      change: `${diff >= 0 ? '+' : ''}${diff.toFixed(2)} / ${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%`,
      range: `${klineItems.length} bars`,
      turnover: `${formatAmount(latestBar.amount || 0)} 成交额`,
    };
  }, [firstBar, klineItems.length, latestBar]);

  const focusTone = featuredStocks.find((item) => item.code === tsCode)?.tone ?? '事件叙事追踪';

  if (status === 'connecting') {
    return (
      <div className="app-shell app-shell-center">
        <div className="panel panel-compact">
          <p className="kicker">AwareStock</p>
          <h1 className="title-xl">Initializing Workspace</h1>
        </div>
      </div>
    );
  }

  if (status === 'error') {
    return (
      <div className="app-shell app-shell-center">
        <div className="panel panel-compact">
          <p className="kicker">Backend</p>
          <h1 className="title-xl">连接失败</h1>
          <p className="muted-copy">请确认后端仍在 8000 端口运行，然后刷新当前页面。</p>
          <button className="action-button" onClick={() => window.location.reload()}>
            重新连接
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <div className="layout-grid">
        <aside className="panel sidebar">
          <div className="sidebar-head">
            <div>
              <p className="kicker">AwareStock</p>
              <h1 className="title-lg">Signal Deck</h1>
            </div>
            <Radar className="icon-accent" />
          </div>

          <div className="search-box">
            <Search className="search-icon" />
            <input
              value={searchQuery}
              onChange={(event) => void handleSearch(event.target.value)}
              placeholder="搜索股票名称或代码"
              className="search-input"
            />
          </div>

          {searchResults.length > 0 && (
            <div className="search-results">
              {searchResults.map((stock) => (
                <button
                  key={stock.ts_code}
                  className="search-result-item"
                  onClick={() => {
                    setTsCode(stock.ts_code);
                    setSearchResults([]);
                    setSearchQuery('');
                  }}
                >
                  <div>
                    <div className="item-title">{stock.name}</div>
                    <div className="item-subtitle">{stock.industry ?? '行业待补充'}</div>
                  </div>
                  <div className="item-code">{stock.ts_code}</div>
                </button>
              ))}
            </div>
          )}

          <section className="sidebar-section">
            <div className="section-head">
              <p className="kicker">Core Universe</p>
              <span className="section-meta">{featuredStocks.length} names</span>
            </div>
            <div className="stock-list">
              {featuredStocks.map((stock) => (
                <button
                  key={stock.code}
                  className={`stock-card ${tsCode === stock.code ? 'stock-card-active' : ''}`}
                  onClick={() => setTsCode(stock.code)}
                >
                  <div className="stock-card-top">
                    <div className="item-title">{stock.name}</div>
                    <TrendingUp className="item-icon" />
                  </div>
                  <div className="stock-card-meta">
                    <span>{stock.industry}</span>
                    <span>{stock.code}</span>
                  </div>
                  <div className="chip">{stock.tone}</div>
                </button>
              ))}
            </div>
          </section>

          <section className="focus-card">
            <p className="kicker">Current Focus</p>
            <div className="focus-row">
              <Sparkles className="item-icon accent" />
              <span>{focusTone}</span>
            </div>
            <div className="focus-row">
              <Landmark className="item-icon soft" />
              <span>{selectedStock?.industry ?? '行业标签待补充'}</span>
            </div>
            <div className="focus-row">
              <Activity className="item-icon warn" />
              <span>{timelineItems.length} 个时间线事件</span>
            </div>
          </section>
        </aside>

        <main className="content-column">
          <section className="panel hero-panel">
            <div className="hero-copy">
              <p className="kicker">Narrative Board</p>
              <div className="hero-title-row">
                <h2 className="title-hero">{selectedStock?.name ?? tsCode}</h2>
                <span className="hero-code">{tsCode}</span>
              </div>
              <p className="muted-copy">
                把价格、成交和事件放在一张桌面里看。它应该像研究台，而不是一张没有层次的满铺行情页。
              </p>
            </div>

            <div className="stats-grid">
              <div className="stat-card">
                <span className="stat-label">Latest Close</span>
                <strong className="stat-value">{stats.latestClose}</strong>
                <span className="stat-note">{latestBar ? formatTradeDate(latestBar.trade_date) : '--'}</span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Window Return</span>
                <strong className="stat-value">{stats.change}</strong>
                <span className="stat-note">起点至今</span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Data Range</span>
                <strong className="stat-value">{stats.range}</strong>
                <span className="stat-note">{stats.turnover}</span>
              </div>
              <div className="stat-card">
                <span className="stat-label">Last Narrative</span>
                <strong className="stat-value">{latestEvent ? formatTradeDate(latestEvent.event_date) : '--'}</strong>
                <span className="stat-note">{latestEvent?.event_type ?? '无事件'}</span>
              </div>
            </div>
          </section>

          <section className="panel chart-panel">
            <div className="chart-head">
              <div>
                <p className="kicker">Price Action</p>
                <div className="chart-title">
                  <CandlestickChart className="icon-accent" />
                  <h3 className="title-md">Candles + Event Markers</h3>
                </div>
              </div>
              <div className="chart-tags">
                <span className="tag">{selectedStock?.market ?? 'A-Share'}</span>
                <span className="tag">{selectedStock?.industry ?? '行业待补充'}</span>
                <span className="tag tag-accent">Event Anchors On</span>
              </div>
            </div>
            <div className="chart-stage">
              <StockChart tsCode={tsCode} />
            </div>
          </section>
        </main>

        <aside className="panel timeline-column">
          <div className="timeline-head">
            <div>
              <p className="kicker">Storyline</p>
              <div className="chart-title">
                <Newspaper className="icon-accent" />
                <h3 className="title-md">Recent Signals</h3>
              </div>
            </div>
          </div>

          <div className="info-grid">
            <div className="info-card">
              <span className="stat-label">Market</span>
              <strong className="info-value">{selectedStock?.market ?? 'A-SHARE'}</strong>
            </div>
            <div className="info-card">
              <span className="stat-label">Industry</span>
              <strong className="info-value">{selectedStock?.industry ?? '待补充'}</strong>
            </div>
            <div className="info-card">
              <span className="stat-label">Narratives</span>
              <strong className="info-value">{timelineItems.length}</strong>
            </div>
          </div>

          <div className="timeline-list">
            {timelineItems.length > 0 ? (
              timelineItems
                .slice(-8)
                .reverse()
                .map((event, index) => (
                  <article key={`${event.event_date}-${event.event_type}-${index}`} className="timeline-card">
                    <div className="timeline-card-top">
                      <div>
                        <p className="timeline-date">{formatTradeDate(event.event_date)}</p>
                        <p className="timeline-type">{event.event_type}</p>
                      </div>
                      <ArrowUpRight className="item-icon" />
                    </div>
                    <p className="timeline-title">
                      {event.title ?? '该事件没有标题，后续可以在 ETL 里补摘要。'}
                    </p>
                  </article>
                ))
            ) : (
              <div className="timeline-empty">当前标的没有可展示的有效事件日期。</div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

export default App;
