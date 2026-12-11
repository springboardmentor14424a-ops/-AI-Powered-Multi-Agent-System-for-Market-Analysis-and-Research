
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from 'recharts';

const statementConfig = {
  income: [
    {
      key: 'revenue',
      label: 'Revenue',
      metrics: ['Total Revenue', 'Operating Revenue'],
    },
    {
      key: 'operatingIncome',
      label: 'Operating Income',
      metrics: ['Operating Income'],
    },
    {
      key: 'netIncome',
      label: 'Net Income',
      metrics: ['Net Income', 'Net Income Common Stockholders'],
    },
  ],

  balance: [
    {
      key: 'assets',
      label: 'Total Assets',
      metrics: ['Total Assets'],
    },
    {
      key: 'liabilities',
      label: 'Total Liabilities',
      metrics: [
        'Total Liabilities Net Minority Interest',
        'Total Liabilities',
      ],
    },
    {
      key: 'equity',
      label: 'Stockholders Equity',
      metrics: [
        'Stockholders Equity',
        'Total Equity Gross Minority Interest',
        'Total Stockholder Equity',
      ],
    },
  ],

  cash: [
    {
      key: 'operating',
      label: 'Operating Cash Flow',
      metrics: ['Operating Cash Flow', 'Cash Flow From Continuing Operating Activities'],
    },
    {
      key: 'investing',
      label: 'Investing Cash Flow',
      metrics: ['Investing Cash Flow', 'Cash Flow From Continuing Investing Activities'],
    },
    {
      key: 'financing',
      label: 'Financing Cash Flow',
      metrics: ['Financing Cash Flow', 'Cash Flow From Continuing Financing Activities'],
    },
  ],
};

function getStatementType(statement) {
  if (statement.includes('income')) return 'income';
  if (statement.includes('balance')) return 'balance';
  if (statement.includes('cash_flow')) return 'cash';

  return null;
}

function findMetric(metrics, candidates) {
  const availableKeys = Object.keys(metrics || {});

  for (const candidate of candidates) {
    const match = availableKeys.find(
      key => key.toLowerCase() === candidate.toLowerCase()
    );

    if (match) return match;
  }

  return null;
}

function formatAxisValue(value) {
  return new Intl.NumberFormat('en-IN', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value);
}

function formatTooltipValue(value) {
  return value == null
    ? '—'
    : Number(value).toLocaleString('en-IN', {
        maximumFractionDigits: 2,
      });
}

export default function FinancialCharts({
  data = [],
  selectedStatement = '',
}) {
  const statementType = getStatementType(selectedStatement);

  if (!statementType || data.length === 0) {
    return null;
  }

  const availableSeries = statementConfig[statementType]
    .map(series => ({
      ...series,
      metricKey: findMetric(data[0]?.metrics, series.metrics),
    }))
    .filter(series => series.metricKey);

  if (availableSeries.length === 0) {
    return (
      <div style={{
        padding: '24px',
        textAlign: 'center',
        color: '#64748B',
        background: '#F8FAFC',
        borderRadius: '10px',
        marginBottom: '20px',
      }}>
        No supported financial metrics are available for visualization.
      </div>
    );
  }

  const chartData = [...data]
    .sort((a, b) => a.period_end.localeCompare(b.period_end))
    .map(record => {
      const chartRecord = {
        period: record.period_end,
      };

      availableSeries.forEach(series => {
        const value = record.metrics?.[series.metricKey];

        chartRecord[series.key] =
          typeof value === 'number' && Number.isFinite(value)
            ? value
            : null;
      });

      return chartRecord;
    });

  return (
    <div style={{
      background: '#F8FAFC',
      border: '1px solid #E2E8F0',
      borderRadius: '12px',
      padding: '20px',
      marginBottom: '24px',
    }}>
      <h3 style={{
        fontSize: '15px',
        fontWeight: 700,
        color: '#172554',
        margin: '0 0 6px',
      }}>
        Financial Performance
      </h3>

      <p style={{
        fontSize: '12px',
        color: '#64748B',
        margin: '0 0 20px',
      }}>
        Comparison of reported financial figures across periods
      </p>

      <div style={{ width: '100%', height: 320 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            margin={{
              top: 10,
              right: 12,
              left: 8,
              bottom: 8,
            }}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="#E2E8F0"
            />

            <XAxis
              dataKey="period"
              tick={{ fontSize: 11, fill: '#64748B' }}
            />

            <YAxis
              tickFormatter={formatAxisValue}
              tick={{ fontSize: 11, fill: '#64748B' }}
              width={65}
            />

            <Tooltip
              formatter={formatTooltipValue}
              contentStyle={{
                borderRadius: '10px',
                border: '1px solid #E2E8F0',
                fontSize: '12px',
              }}
            />

            <Legend
              wrapperStyle={{
                fontSize: '12px',
                paddingTop: '12px',
              }}
            />

            {availableSeries.map(series => (
              <Bar
                key={series.key}
                dataKey={series.key}
                name={series.label}
                fill={{
                  revenue: '#2563EB',
                  operatingIncome: '#0D9488',
                  netIncome: '#8B5CF6',
                  assets: '#2563EB',
                  liabilities: '#F59E0B',
                  equity: '#0D9488',
                  operating: '#2563EB',
                  investing: '#8B5CF6',
                  financing: '#0D9488',
                }[series.key]}
                radius={[4, 4, 0, 0]}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
