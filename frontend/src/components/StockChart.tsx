import { useEffect, useRef } from 'react';
import axios from 'axios';
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  type BusinessDay,
  type IChartApi,
  type ISeriesApi,
  type SeriesMarker,
  type Time,
} from 'lightweight-charts';

type StockChartProps = {
  tsCode: string;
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
  payload_json?: string | null;
};

type KlineResponse = {
  ts_code: string;
  items: KlineItem[];
};

type TimelineResponse = {
  ts_code: string;
  items: TimelineItem[];
};

const isYYYYMMDD = (value: string) => /^\d{8}$/.test(value);

const toBusinessDay = (value: string): BusinessDay => ({
  year: Number(value.slice(0, 4)),
  month: Number(value.slice(4, 6)),
  day: Number(value.slice(6, 8)),
});

export function StockChart({ tsCode }: StockChartProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick', Time> | null>(null);

  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container) {
      return;
    }

    const chart = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight || 600,
      layout: {
        background: { type: ColorType.Solid, color: '#0a0a0a' },
        textColor: '#d1d5db',
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: '#1f2937' },
        horzLines: { color: '#1f2937' },
      },
      crosshair: {
        vertLine: { color: '#334155' },
        horzLine: { color: '#334155' },
      },
      rightPriceScale: {
        borderColor: '#374151',
      },
      timeScale: {
        borderColor: '#374151',
      },
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#ef4444',
      downColor: '#22c55e',
      borderVisible: false,
      wickUpColor: '#ef4444',
      wickDownColor: '#22c55e',
      priceLineVisible: false,
      lastValueVisible: true,
    });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;

    const handleResize = () => {
      if (!chartRef.current || !chartContainerRef.current) {
        return;
      }

      chartRef.current.resize(
        chartContainerRef.current.clientWidth,
        chartContainerRef.current.clientHeight || 600,
      );
    };

    const fetchData = async () => {
      try {
        const [klineRes, timelineRes] = await Promise.all([
          axios.get<KlineResponse>(`/api/v1/stocks/${tsCode}/kline`),
          axios.get<TimelineResponse>(`/api/v1/stocks/${tsCode}/timeline`),
        ]);

        const klineData = klineRes.data.items
          .filter((item) => isYYYYMMDD(item.trade_date))
          .map((item) => ({
            time: toBusinessDay(item.trade_date),
            open: item.open,
            high: item.high,
            low: item.low,
            close: item.close,
          }));

        candleSeries.setData(klineData);

        const markers: SeriesMarker<Time>[] = timelineRes.data.items
          .filter((event) => isYYYYMMDD(event.event_date))
          .map((event) => ({
            time: toBusinessDay(event.event_date),
            position: 'aboveBar',
            color: event.event_type === 'limit' ? '#eab308' : '#3b82f6',
            shape: 'circle',
            text: event.event_type === 'limit' ? 'L' : 'E',
          }));

        createSeriesMarkers(candleSeries, markers);
        chart.timeScale().fitContent();
      } catch (error) {
        console.error('Failed to fetch chart data:', error);
      }
    };

    window.addEventListener('resize', handleResize);
    void fetchData();

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
    };
  }, [tsCode]);

  return <div ref={chartContainerRef} className="h-full w-full" />;
}
