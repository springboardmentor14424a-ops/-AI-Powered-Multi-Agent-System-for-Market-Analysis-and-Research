
import { useEffect, useRef } from 'react';
import {
  createChart,
  ColorType,
  LineSeries,
} from 'lightweight-charts';

const LINE_COLORS = [
  '#2563EB',
  '#16A34A',
  '#D97706',
];

function ComparisonChart({ stocks = [] }) {
  const chartContainerRef = useRef(null);

  useEffect(() => {
    if (!chartContainerRef.current || stocks.length === 0) {
      return;
    }

    const chart = createChart(chartContainerRef.current, {
      width: chartContainerRef.current.clientWidth,
      height: 400,

      layout: {
        background: {
          type: ColorType.Solid,
          color: '#FFFFFF',
        },
        textColor: '#334155',
      },

      grid: {
        vertLines: { color: '#F1F5F9' },
        horzLines: { color: '#F1F5F9' },
      },

      rightPriceScale: {
        borderColor: '#E2E8F0',
      },

      timeScale: {
        borderColor: '#E2E8F0',
        timeVisible: false,
      },

      localization: {
        priceFormatter: price => `${price.toFixed(2)}%`,
      },
    });

    stocks.forEach((stock, index) => {
      const history = stock.price_history || [];

      if (history.length === 0) return;

      const validHistory = history
        .filter(row =>
          row.date &&
          Number.isFinite(Number(row.close)) &&
          Number(row.close) > 0
        )
        .sort((a, b) => a.date.localeCompare(b.date));

      if (validHistory.length === 0) return;

      const startingPrice = Number(validHistory[0].close);

      const lineData = validHistory.map(row => ({
        time: row.date,
        value:
          ((Number(row.close) - startingPrice) / startingPrice) * 100,
      }));

      const lineSeries = chart.addSeries(LineSeries, {
        color: LINE_COLORS[index % LINE_COLORS.length],
        lineWidth: 2,
        title: stock.ticker,
        priceFormat: {
          type: 'custom',
          formatter: price => `${price.toFixed(2)}%`,
        },
      });

      lineSeries.setData(lineData);
    });

    chart.timeScale().fitContent();

    const resizeObserver = new ResizeObserver(entries => {
      const width = entries[0].contentRect.width;

      if (width > 0) {
        chart.applyOptions({ width });
      }
    });

    resizeObserver.observe(chartContainerRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
    };
  }, [stocks]);

  return (
    <div style={{ width: '100%' }}>
      <div
        ref={chartContainerRef}
        style={{
          width: '100%',
          height: '400px',
        }}
      />
    </div>
  );
}

export default ComparisonChart;
