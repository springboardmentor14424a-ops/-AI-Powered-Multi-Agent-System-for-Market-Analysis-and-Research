import { jsPDF } from 'jspdf';
import type { AgentStructuredOutput, ConsolidatedReport } from '../types/stockpilot.ts';

function formatAgentSectionMd(title: string, agent: AgentStructuredOutput): string {
  const lines: string[] = [];
  lines.push(`## ${title} (Status: ${agent.status.toUpperCase()})`);
  lines.push('');
  lines.push(agent.summary);
  lines.push('');

  if (agent.metrics.length > 0) {
    lines.push('| Metric | Value | Status | Formula |');
    lines.push('| --- | --- | --- | --- |');
    for (const m of agent.metrics) {
      lines.push(`| ${m.name} | ${m.formatted} | ${m.status} | \`${m.formula}\` |`);
    }
    lines.push('');
  }

  if (agent.findings.length > 0) {
    lines.push('### Evidence-Tagged Findings');
    for (const f of agent.findings) {
      const link = f.sourceUrl ? ` ([Source](${f.sourceUrl}))` : '';
      lines.push(`- **[${f.claimType}]** ${f.statement} — *${f.evidenceRef}*${link}`);
    }
    lines.push('');
  }

  if (agent.positiveFactors.length > 0) {
    lines.push('### Supportive Factors');
    agent.positiveFactors.forEach((p) => lines.push(`- ${p}`));
    lines.push('');
  }

  if (agent.negativeFactors.length > 0) {
    lines.push('### Risk / Negative Factors');
    agent.negativeFactors.forEach((n) => lines.push(`- ${n}`));
    lines.push('');
  }

  if (agent.dataGaps.length > 0) {
    lines.push('### Data Gaps');
    agent.dataGaps.forEach((g) => lines.push(`- ${g}`));
    lines.push('');
  }

  return lines.join('\n');
}

export function buildReportMarkdown(report: ConsolidatedReport): string {
  const lines: string[] = [];
  lines.push(`# ${report.title}`);
  lines.push('');
  lines.push(
    `- **Report Version:** v${report.version} (${report.status.toUpperCase()})` +
      `\n- **Task ID:** \`${report.taskId}\`` +
      `\n- **Generated At:** ${report.generatedAt}` +
      `\n- **Instrument:** ${report.instrument.companyName} (${report.instrument.exchange}: ${report.instrument.ticker}, Currency: ${report.instrument.currency})` +
      `\n- **Analysis Period:** ${report.period} (${report.historicalPriceSummary.dateFrom} to ${report.historicalPriceSummary.dateTo})` +
      `\n- **Data Mode:** ${report.dataSourceMode.toUpperCase()} · Provider: ${report.validationSummary.provider}`,
  );
  lines.push('');

  lines.push('## 1. Executive Summary');
  lines.push(report.executiveSummary);
  lines.push('');

  lines.push('## 2. Company Overview');
  lines.push(report.companyOverview.summary);
  lines.push(
    `- **Sector:** ${report.companyOverview.sector ?? 'Unavailable'} | **Industry:** ${
      report.companyOverview.industry ?? 'Unavailable'
    } | **Market Cap:** ${report.companyOverview.marketCapFormatted}`,
  );
  lines.push('');

  lines.push('## 3. Historical Price & Coverage Summary');
  lines.push(
    `- **Latest Close:** ${report.historicalPriceSummary.latestClose ?? 'Unavailable'} ${report.instrument.currency}\n` +
      `- **Period Cumulative Return:** ${report.historicalPriceSummary.periodReturnPct ?? 'Unavailable'}%\n` +
      `- **Period High / Low:** ${report.historicalPriceSummary.periodHigh ?? 'N/A'} / ${report.historicalPriceSummary.periodLow ?? 'N/A'}\n` +
      `- **Valid Observations:** ${report.historicalPriceSummary.observations} (Provenance: ${report.validationSummary.provenance}, Basis: ${report.validationSummary.priceBasis})`,
  );
  lines.push('');

  lines.push(formatAgentSectionMd('4. Fundamental Analysis', report.fundamentalSection));
  lines.push(formatAgentSectionMd('5. Technical Analysis', report.technicalSection));

  if (report.technicalSection.mlBaseline) {
    const ml = report.technicalSection.mlBaseline;
    lines.push('### Statistical / ML Walk-Forward Baseline');
    if (ml.status === 'executed') {
      lines.push(
        `- **Model:** ${ml.modelName}\n- **Train / Test Sessions:** ${ml.trainSamples} / ${ml.testSamples}\n- **Out-of-Sample Accuracy:** ${ml.accuracy}% (Majority-Class Baseline: ${ml.baselineUpRate}%)\n- **Notice:** ${ml.nonPredictiveNotice}`,
      );
    } else {
      lines.push(`- **Status:** Unavailable — ${ml.reason}`);
    }
    lines.push('');
  }

  lines.push(formatAgentSectionMd('6. News & Sentiment Analysis', report.newsSection));
  if (report.newsSection.newsItems && report.newsSection.newsItems.length > 0) {
    lines.push('| Headline | Publisher | Published | Sentiment | Link |');
    lines.push('| --- | --- | --- | --- | --- |');
    for (const item of report.newsSection.newsItems) {
      lines.push(
        `| ${item.headline.replace(/\|/g, '/')} | ${item.publisher} | ${item.publishedAt ?? 'Unknown'} | ${item.sentiment} | [Article](${item.url}) |`,
      );
    }
    lines.push('');
  }

  lines.push(formatAgentSectionMd('7. Risk Assessment', report.riskSection));

  lines.push('## 8. Cross-Agent Conflicts & Disagreements');
  if (report.conflicts.length === 0) {
    lines.push('No major cross-agent contradictions detected.');
  } else {
    for (const c of report.conflicts) {
      lines.push(`- **[${c.severity.toUpperCase()}] ${c.title}:** ${c.description}`);
    }
  }
  lines.push('');

  lines.push('## 9. Scenario Discussion');
  lines.push(`- **Constructive (Bull) Case:** ${report.scenarios.bull}`);
  lines.push(`- **Baseline Case:** ${report.scenarios.base}`);
  lines.push(`- **Downside (Bear) Case:** ${report.scenarios.bear}`);
  lines.push('');

  lines.push('## 10. Missing Information & Limitations');
  report.missingInformation.forEach((m) => lines.push(`- Missing: ${m}`));
  report.uncertaintyAndLimitations.forEach((l) => lines.push(`- Limitation: ${l}`));
  lines.push('');

  lines.push('## 11. Source References');
  for (const s of report.sources) {
    const link = s.url ? ` — ${s.url}` : '';
    lines.push(`- **${s.title}** (${s.provider}, ${s.sourceType}, retrieved ${s.retrievedAt})${link}`);
  }
  lines.push('');

  lines.push('## 12. Methodology & Disclaimer');
  report.methodologyNotes.forEach((n) => lines.push(`- ${n}`));
  lines.push('');
  lines.push(`> ${report.disclaimer}`);

  return lines.join('\n');
}

export function downloadMarkdownReport(report: ConsolidatedReport): void {
  const md = buildReportMarkdown(report);
  const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_${report.period}_v${report.version}.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function downloadPdfReport(report: ConsolidatedReport): void {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 44;
  const maxLineWidth = pageWidth - margin * 2;
  let y = 52;

  const ensureSpace = (needed: number) => {
    if (y + needed > pageHeight - 48) {
      doc.addPage();
      y = 48;
    }
  };

  const addHeading = (text: string, size = 13) => {
    ensureSpace(28);
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(size);
    doc.setTextColor(15, 23, 42);
    const wrapped = doc.splitTextToSize(text, maxLineWidth) as string[];
    doc.text(wrapped, margin, y);
    y += wrapped.length * (size + 4) + 4;
  };

  const addParagraph = (text: string, size = 10, color: [number, number, number] = [51, 65, 85]) => {
    if (!text) return;
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(size);
    doc.setTextColor(...color);
    const wrapped = doc.splitTextToSize(text, maxLineWidth) as string[];
    for (const line of wrapped) {
      ensureSpace(size + 5);
      doc.text(line, margin, y);
      y += size + 4;
    }
    y += 4;
  };

  const addBullet = (text: string) => {
    addParagraph(`• ${text}`, 9.5);
  };

  // Header Banner
  addHeading(report.title, 16);
  addParagraph(
    `Version: v${report.version} (${report.status.toUpperCase()})  |  Task ID: ${report.taskId}  |  Generated: ${report.generatedAt}`,
    9,
    [100, 116, 139],
  );
  addParagraph(
    `Exchange: ${report.instrument.exchange}  |  Ticker: ${report.instrument.ticker}  |  Currency: ${report.instrument.currency}  |  Period: ${report.period} (${report.historicalPriceSummary.dateFrom} to ${report.historicalPriceSummary.dateTo})  |  Mode: ${report.dataSourceMode.toUpperCase()}`,
    9,
    [15, 118, 110],
  );

  doc.setDrawColor(226, 232, 240);
  doc.line(margin, y, pageWidth - margin, y);
  y += 16;

  addHeading('1. Executive Summary');
  addParagraph(report.executiveSummary);

  addHeading('2. Company Overview & Price Summary');
  addParagraph(report.companyOverview.summary);
  addBullet(
    `Sector: ${report.companyOverview.sector ?? 'Unavailable'} | Industry: ${
      report.companyOverview.industry ?? 'Unavailable'
    } | Market Cap: ${report.companyOverview.marketCapFormatted}`,
  );
  addBullet(
    `Latest Close: ${report.historicalPriceSummary.latestClose ?? 'N/A'} ${report.instrument.currency} | Period Return: ${
      report.historicalPriceSummary.periodReturnPct ?? 'N/A'
    }% | High/Low: ${report.historicalPriceSummary.periodHigh ?? 'N/A'} / ${report.historicalPriceSummary.periodLow ?? 'N/A'} | Sessions: ${
      report.historicalPriceSummary.observations
    }`,
  );

  const sections: Array<[string, AgentStructuredOutput]> = [
    ['3. Fundamental Analysis', report.fundamentalSection],
    ['4. Technical Analysis', report.technicalSection],
    ['5. News & Sentiment Analysis', report.newsSection],
    ['6. Risk Assessment', report.riskSection],
  ];

  for (const [heading, agent] of sections) {
    addHeading(`${heading} (${agent.status.toUpperCase()})`);
    addParagraph(agent.summary);
    for (const m of agent.metrics) {
      addBullet(`${m.name}: ${m.formatted} [Formula: ${m.formula}] (${m.status})`);
    }
    for (const f of agent.findings) {
      addBullet(`[${f.claimType}] ${f.statement} — ${f.evidenceRef}${f.sourceUrl ? ` | Source: ${f.sourceUrl}` : ""}`);
    }
  }

  addHeading('7. Cross-Agent Conflicts & Disagreements');
  if (report.conflicts.length === 0) {
    addParagraph('No major cross-agent contradictions detected.');
  } else {
    for (const c of report.conflicts) {
      addBullet(`[${c.severity.toUpperCase()}] ${c.title}: ${c.description}`);
    }
  }

  addHeading('8. Scenarios, Limitations & Sources');
  addBullet(`Bull Scenario: ${report.scenarios.bull}`);
  addBullet(`Base Scenario: ${report.scenarios.base}`);
  addBullet(`Bear Scenario: ${report.scenarios.bear}`);
  for (const missing of report.missingInformation) {
    addBullet(`Missing information: ${missing}`);
  }
  for (const lim of report.uncertaintyAndLimitations) {
    addBullet(`Limitation: ${lim}`);
  }
  for (const src of report.sources) {
    addBullet(`${src.title} (${src.provider}, ${src.sourceType}, retrieved ${src.retrievedAt})${src.url ? ` — ${src.url}` : ''}`);
  }

  addHeading('9. Methodology & Research Disclaimer');
  for (const note of report.methodologyNotes) {
    addBullet(note);
  }
  addParagraph(report.disclaimer, 8.5, [100, 116, 139]);

  doc.save(
    `StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_${report.period}_v${report.version}.pdf`,
  );
}
