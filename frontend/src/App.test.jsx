import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import App from './App';
import MultiAgentHub from './components/MultiAgentHub';
import api from './api/axios';

vi.mock('./api/axios', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    interceptors: { request: { use: vi.fn() } },
  },
}));

describe('StockMind AI Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    window.history.pushState({}, '', '/');
  });

  it('renders the landing page with hero heading, features, and how it works', () => {
    render(<App />);
    expect(
      screen.getByText(/Intelligent Stock Research\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Powered by Multi-Agent AI\./i)
    ).toBeInTheDocument();
    expect(screen.getByText('Fundamental Analysis')).toBeInTheDocument();
    expect(screen.getByText('Technical Analysis')).toBeInTheDocument();
    expect(screen.getByText('News & Sentiment Intelligence')).toBeInTheDocument();
    expect(screen.getByText('Risk Assessment')).toBeInTheDocument();
    expect(screen.getByText('AI-Powered Reports')).toBeInTheDocument();
    expect(screen.getByText('Smart Watchlists')).toBeInTheDocument();
    expect(screen.getByText('Search Stock')).toBeInTheDocument();
    expect(screen.getByText('Collect Market Data')).toBeInTheDocument();
  });

  it('redirects unauthenticated /dashboard access to /login', async () => {
    window.history.pushState({}, '', '/dashboard');
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText(/Welcome Back/i)).toBeInTheDocument();
    });
  });

  it('submits registration form and redirects to /login on success', async () => {
    api.post.mockResolvedValueOnce({
      data: {
        message: 'User registered successfully',
        user: { id: 1, full_name: 'Jane Doe', email: 'jane@example.com' },
      },
    });

    window.history.pushState({}, '', '/register');
    render(<App />);

    fireEvent.change(screen.getByPlaceholderText(/John Doe/i), {
      target: { value: 'Jane Doe' },
    });
    fireEvent.change(screen.getByPlaceholderText(/you@example.com/i), {
      target: { value: 'jane@example.com' },
    });

    const passwordInputs = screen.getAllByPlaceholderText('••••••••');
    fireEvent.change(passwordInputs[0], {
      target: { value: 'StrongPass123!' },
    });
    fireEvent.change(passwordInputs[1], {
      target: { value: 'StrongPass123!' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Create Account/i }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/auth/register', {
        full_name: 'Jane Doe',
        email: 'jane@example.com',
        password: 'StrongPass123!',
      });
    });
  });

  it('renders MultiAgentHub tabs including validation, conflicts, report exports, source links, and data limitations', () => {
    const mockData = {
      symbol: 'AAPL',
      composite_verdict: 'Moderate Buy',
      composite_score: 72.5,
      risk_adjusted_conviction: 68.0,
      supervisor_engine: 'LangGraph StateGraph Supervisor',
      history_id: 42,
      executive_summary: 'Consolidated supervisor summary for AAPL.',
      detected_conflicts: ['[Moderate] Quality vs. Valuation Tension'],
      conflict_resolutions: ['Monitor pullback entries.'],
      execution_trace: [
        { step: 1, node: 'supervisor', role: 'LangGraph Supervisor', decision: 'Dispatched workers.' },
      ],
      performance_metrics: {
        total_latency_ms: 1450.2,
        total_latency_sec: 1.45,
        node_latencies_ms: { fundamental_agent: 350.0 },
        llm_calls: 0,
        estimated_input_tokens: 0,
        estimated_output_tokens: 0,
        estimated_cost_usd: 0.0,
        execution_mode: 'Hybrid Quantitative + Local ML',
      },
      weekly_prediction: {
        current_price: 200.0,
        predicted_price_1w: 203.5,
        expected_change_pct: 1.75,
        expected_range_low: 196.0,
        expected_range_high: 211.0,
        direction: 'Bullish',
        confidence_pct: 64.0,
        methodology: 'ML + Consensus',
        forecast_series: [
          { date: '2026-12-01', type: 'historical', actual_price: 199.0, predicted_price: 199.0 },
          { date: '2026-12-02', type: 'forecast', actual_price: null, predicted_price: 203.5, upper_band: 211.0, lower_band: 196.0 },
        ],
      },
      fundamental: {
        financial_health_score: 82.0,
        financial_health_summary: 'Strong financials',
        strengths: ['High ROE'],
        weaknesses: ['High P/E'],
        ratios: { pe_ratio: 35.0, eps: 6.5, roe: 100.0, debt_to_equity: 0.8, current_ratio: 1.1, net_profit_margin: 25.0, roa: 30.0 },
        revenue: 3.8e11,
        net_income: 9.5e10,
        eps: 6.5,
        total_debt: 9.0e10,
        ai_generated_report: 'Health report',
      },
      technical: {
        overall_signal: 'Buy',
        signal_score: 35,
        summary: 'Bullish momentum',
        indicators: { sma_20: 198.0, sma_50: 195.0, sma_200: 185.0, rsi_14: 58.0, macd_hist: 0.5 },
        bullish_signals: ['Above SMA 20'],
        bearish_signals: [],
      },
      news_sentiment: {
        overall_sentiment: 'Positive',
        overall_score: 0.35,
        positive_count: 1,
        negative_count: 0,
        neutral_count: 0,
        executive_summary: 'Positive press coverage.',
        articles: [
          {
            headline: 'Apple hits new milestone',
            description: 'Strong services revenue.',
            source: 'Yahoo Finance',
            published_at: '2026-12-18',
            url: 'https://finance.yahoo.com/quote/AAPL',
            sentiment: 'Positive',
            sentiment_score: 0.8,
          },
        ],
      },
      risk: {
        risk_level: 'Low',
        risk_score: 30,
        volatility_annualized: 21.5,
        beta: 1.05,
        max_drawdown: -14.2,
        standard_deviation_daily: 1.35,
        standard_deviation_annualized: 21.5,
        summary: 'Low risk equity profile.',
        market_risks: ['Contained volatility'],
      },
      validation_report: {
        symbol: 'AAPL',
        overall_valid: true,
        validation_score: 100.0,
        conflict_count: 1,
        summary: 'Validation PASSED',
        checks: [
          { agent_name: 'Fundamental Analysis Agent', is_valid: true, completeness_score: 100.0, validated_metrics_count: 10, warnings: [] },
        ],
        conflicting_findings: [
          {
            conflict_id: 'CONF-QUAL-VALUATION',
            agents_involved: ['Fundamental Analysis Agent'],
            severity: 'Moderate',
            title: 'High Profitability vs. Premium Valuation Multiple',
            description: 'Elevated P/E multiple.',
            resolution: 'Wait for pullbacks.',
          },
        ],
      },
      generated_report: {
        symbol: 'AAPL',
        company_name: 'Apple Inc.',
        report_title: 'Institutional Equity Research Report: Apple Inc. (AAPL)',
        generated_at: '2026-12-24T10:30:00Z',
        rating: 'Moderate Buy',
        composite_score: 72.5,
        risk_adjusted_conviction: 68.0,
        risk_level: 'Low',
        agent_timestamps: {
          'Fundamental Agent': '2026-12-24T10:29:55Z',
          'Report Generation Agent': '2026-12-24T10:30:00Z',
        },
        executive_summary: 'Consolidated research report.',
        sections: [
          {
            section_key: 'company_overview',
            title: '1. Company Overview',
            content: 'Apple overview.',
            factual_data: ['Issuer: Apple Inc. (AAPL) | Exchange: NMS'],
            calculated_metrics: ['Composite Score: 72.5/100'],
            ai_interpretations: ['Strong ecosystem moat.'],
          },
        ],
        key_highlights: ['Strong ROE'],
        key_risks: ['High valuation'],
        source_links: [
          { title: 'Apple Inc. Quote', source: 'Yahoo Finance', url: 'https://finance.yahoo.com/quote/AAPL', published_at: '2026-12-18', retrieved_at: '2026-12-24T10:29:55Z', category: 'Financial Data' },
        ],
        data_limitations: ['1-year historical daily window lookback.'],
        markdown_report: '# Report',
        html_report: '<html></html>',
        disclaimer: 'Informational research only.',
      },
    };

    // Loading state renders multi-step Research Task Status before transitioning cleanly
    const { rerender } = render(<MultiAgentHub data={null} loading={true} symbol="AAPL" onRefresh={vi.fn()} />);
    expect(screen.getByText(/Research Task Status: Orchestrating LangGraph/i)).toBeInTheDocument();
    rerender(<MultiAgentHub data={mockData} loading={false} symbol="AAPL" onRefresh={vi.fn()} />);
    expect(screen.getByText(/Research Task Status:/i)).toBeInTheDocument();

    // Overview displays 1-week forecast & verdict
    expect(screen.getByText(/Moderate Buy/i)).toBeInTheDocument();
    expect(screen.getByText(/LangGraph 1-Week/i)).toBeInTheDocument();

    // Switch to Validation & Conflicts tab
    fireEvent.click(screen.getByRole('button', { name: /Validation & Conflicts/i }));
    expect(screen.getByText(/ALL OUTPUTS VALID/i)).toBeInTheDocument();
    expect(screen.getByText(/High Profitability vs. Premium Valuation Multiple/i)).toBeInTheDocument();

    // Switch to Report Agent tab
    fireEvent.click(screen.getByRole('button', { name: /Report Agent/i }));
    expect(screen.getByText(/Download .PDF/i)).toBeInTheDocument();
    expect(screen.getByText(/Download .MD/i)).toBeInTheDocument();
    expect(screen.getByText(/Print \/ Save PDF/i)).toBeInTheDocument();
    expect(screen.getByText(/1\. Company Overview/i)).toBeInTheDocument();
    expect(screen.getByText(/Issuer: Apple Inc\./i)).toBeInTheDocument();
    expect(screen.getByText(/Composite Score: 72\.5\/100/i)).toBeInTheDocument();
    expect(screen.getByText(/Strong ecosystem moat\./i)).toBeInTheDocument();
    expect(screen.getByText(/Apple Inc. Quote/i)).toBeInTheDocument();
    expect(screen.getByText(/1-year historical daily window lookback/i)).toBeInTheDocument();
    expect(screen.getByText(/Stored in DB \(#42\)/i)).toBeInTheDocument();

    // Switch to LangGraph Supervisor tab & verify Response Time + Cost telemetry
    fireEvent.click(screen.getByRole('button', { name: /LangGraph Supervisor/i }));
    expect(screen.getByText(/1.45s \(1450.2ms\)/i)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.000000/i)).toBeInTheDocument();
  });
});

