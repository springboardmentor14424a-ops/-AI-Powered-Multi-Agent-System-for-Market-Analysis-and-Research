import React, { useState } from "react";
import axios from "axios";

const API = "http://127.0.0.1:8000";

const EXAMPLES = [
    "Analyze Infosys stock and provide its financial performance, technical indicators, and recent news.",
    "Give me a full research report on RELIANCE including risks.",
    "Analyze TCS stock with fundamental analysis and recent news."
];

const KIND_LABELS = {
    fact: "FACT",
    calculated: "CALCULATED",
    ai: "AI INTERPRETATION"
};

const ReportGenerator = ({ token }) => {
    const [request, setRequest] = useState(EXAMPLES[1]);
    const [ticker, setTicker] = useState("");
    const [market, setMarket] = useState("NSE");
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [downloading, setDownloading] = useState("");
    const [error, setError] = useState("");
    const [isHovered, setIsHovered] = useState(false);

    const authHeaders = { Authorization: `Bearer ${token}` };

    const generate = async () => {
        if (request.trim().length < 3) {
            setError("Please describe the report you want.");
            return;
        }

        try {
            setLoading(true);
            setError("");
            setData(null);

            const body = { request: request.trim(), market: market };

            if (ticker.trim()) {
                body.ticker = ticker.trim();
            }

            const response = await axios.post(`${API}/report/generate`, body, {
                headers: authHeaders,
                timeout: 240000
            });

            setData(response.data);
        } catch (err) {
            console.error("Report Error:", err);
            setError(
                err.response?.data?.detail ||
                "Unable to generate the research report."
            );
        } finally {
            setLoading(false);
        }
    };

    const readBlobError = async (err) => {
        try {
            const text = await err.response.data.text();
            return JSON.parse(text).detail;
        } catch {
            return null;
        }
    };

    const download = async (format) => {
        if (!data?.report) return;

        try {
            setDownloading(format);
            setError("");

            const response = await axios.post(
                `${API}/report/export/${format}`,
                { report: data.report },
                { headers: authHeaders, responseType: "blob" }
            );

            const extension = format === "pdf" ? "pdf" : "md";
            const stem = data.report.meta.file_stem || "research_report";
            const url = window.URL.createObjectURL(new Blob([response.data]));
            const link = document.createElement("a");

            link.href = url;
            link.download = `${stem}.${extension}`;
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);
        } catch (err) {
            console.error("Export Error:", err);
            const detail = await readBlobError(err);
            setError(detail || `Unable to download the ${format} file.`);
        } finally {
            setDownloading("");
        }
    };

    const kindStyle = (kind) => {
        if (kind === "fact") return styles.kindFact;
        if (kind === "calculated") return styles.kindCalc;
        return styles.kindAi;
    };

    const KindBadge = ({ kind }) =>
        kind ? (
            <span style={{ ...styles.kindBadge, ...kindStyle(kind) }}>
                {KIND_LABELS[kind]}
            </span>
        ) : null;

    // Turns a plain "KIND LABEL" string from table cells back into a badge
    const renderCell = (value) => {
        const text = value == null ? "" : String(value);

        if (text.startsWith("http")) {
            return (
                <a
                    href={text}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={styles.link}
                >
                    {text.length > 45 ? `${text.slice(0, 42)}...` : text}
                </a>
            );
        }

        const kind = Object.keys(KIND_LABELS).find(
            (key) => KIND_LABELS[key] === text
        );

        return kind ? <KindBadge kind={kind} /> : text;
    };

    const severityStyle = (severity) => {
        if (severity === "High") return styles.sevHigh;
        if (severity === "Medium") return styles.sevMedium;
        return styles.sevLow;
    };

    const sentimentStyle = (sentiment) => {
        if (sentiment === "Positive") return styles.sevLow;
        if (sentiment === "Negative") return styles.sevHigh;
        return styles.sevNeutral;
    };

    const formatStatus = (status) =>
        status === "partial"
            ? { label: "Partial report", style: styles.sevMedium }
            : status === "complete"
                ? { label: "Complete report", style: styles.sevLow }
                : { label: status, style: styles.sevHigh };

    const renderBlock = (block, index) => {
        switch (block.type) {
            case "metrics":
                return (
                    <div key={index} style={styles.tableWrap}>
                        <table style={styles.table}>
                            <thead>
                                <tr>
                                    {["Item", "Value", "Type", "Source / as of"].map((h) => (
                                        <th key={h} style={styles.th}>{h}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {block.rows.map((row, i) => (
                                    <tr key={i}>
                                        <td style={styles.td}>{row.label}</td>
                                        <td style={{ ...styles.td, fontWeight: 600 }}>{row.value}</td>
                                        <td style={styles.td}><KindBadge kind={row.kind} /></td>
                                        <td style={{ ...styles.td, color: "#64748b" }}>
                                            {row.source}
                                            {row.as_of && (
                                                <div style={styles.asOf}>as of {row.as_of}</div>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                );

            case "text":
                return (
                    <p key={index} style={styles.paragraph}>
                        <KindBadge kind={block.kind} /> {block.text}
                    </p>
                );

            case "list":
                return (
                    <div key={index} style={styles.listBlock}>
                        {block.title && (
                            <div style={styles.listTitle}>
                                <KindBadge kind={block.kind} /> {block.title}
                            </div>
                        )}
                        <ul style={styles.list}>
                            {block.items.map((item, i) => (
                                <li key={i} style={{ marginBottom: "5px" }}>
                                    {!block.title && <KindBadge kind={block.kind} />}{" "}
                                    {item}
                                </li>
                            ))}
                        </ul>
                    </div>
                );

            case "notice":
                return (
                    <div
                        key={index}
                        style={{
                            ...styles.notice,
                            ...(block.level === "info" ? styles.noticeInfo : styles.noticeWarn)
                        }}
                    >
                        {block.text}
                    </div>
                );

            case "table":
                return (
                    <div key={index} style={styles.tableWrap}>
                        {block.title && <div style={styles.listTitle}>{block.title}</div>}
                        <table style={styles.table}>
                            <thead>
                                <tr>
                                    {block.columns.map((c) => (
                                        <th key={c} style={styles.th}>{c}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {block.rows.map((row, i) => (
                                    <tr key={i}>
                                        {row.map((cell, j) => (
                                            <td key={j} style={styles.td}>
                                                {renderCell(cell)}
                                            </td>
                                        ))}
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                );

            case "news":
                return (
                    <div key={index} style={styles.tableWrap}>
                        {block.items.map((item, i) => (
                            <div key={i} style={styles.newsRow}>
                                <span style={{ ...styles.badge, ...sentimentStyle(item.sentiment) }}>
                                    {item.sentiment}
                                </span>
                                <div style={{ flex: 1 }}>
                                    <div style={styles.newsTitle}>
                                        {item.url ? (
                                            <a
                                                href={item.url}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                style={styles.link}
                                            >
                                                {item.title}
                                            </a>
                                        ) : (
                                            item.title
                                        )}
                                    </div>
                                    <div style={styles.asOf}>
                                        {item.source} | {item.published_at || "Date unavailable"} |
                                        Event: {item.event}
                                        {item.official && " | Official announcement"}
                                        {item.uncertain && " | Unconfirmed"}
                                    </div>
                                </div>
                                <KindBadge kind="ai" />
                            </div>
                        ))}
                    </div>
                );

            case "conflicts":
                return (
                    <div key={index} style={styles.conflictBox}>
                        {block.items.map((c, i) => (
                            <div key={i} style={styles.conflictItem}>
                                <div style={styles.conflictHead}>
                                    <strong>{c.agents.join(" vs ")}</strong>
                                    <span style={{ ...styles.badge, ...severityStyle(c.severity) }}>
                                        {c.severity}
                                    </span>
                                </div>
                                <p style={styles.paragraph}>
                                    <KindBadge kind="calculated" /> {c.message}
                                </p>
                                <ul style={styles.list}>
                                    {c.details.map((d) => (
                                        <li key={d}>{d}</li>
                                    ))}
                                </ul>
                                <p style={styles.paragraph}>
                                    <KindBadge kind="ai" /> Why both can be valid: {c.context}
                                </p>
                                <p style={styles.asOf}>{c.resolution}</p>
                            </div>
                        ))}
                    </div>
                );

            default:
                return null;
        }
    };

    const report = data?.report;

    return (
        <div style={styles.container}>
            <div style={styles.header}>
                <h2 style={styles.heading}>Research Report</h2>
                <p style={styles.subtitle}>
                    Runs all agents through the supervisor and combines their
                    findings into one report. Every item is tagged as fact,
                    calculated metric or AI interpretation. Download it as PDF
                    or Markdown.
                </p>
            </div>

            {/* INPUT */}
            <div style={styles.card}>
                <label style={styles.controlLabel}>Report request</label>
                <textarea
                    value={request}
                    onChange={(e) => setRequest(e.target.value)}
                    rows={3}
                    style={styles.textarea}
                />

                <div style={styles.exampleRow}>
                    {EXAMPLES.map((example) => (
                        <button
                            key={example}
                            onClick={() => setRequest(example)}
                            style={styles.exampleButton}
                        >
                            {example.length > 52 ? `${example.slice(0, 52)}...` : example}
                        </button>
                    ))}
                </div>

                <div style={styles.controlBar}>
                    <div style={styles.inputGroup}>
                        <label style={styles.controlLabel}>Ticker (optional)</label>
                        <input
                            type="text"
                            value={ticker}
                            onChange={(e) => setTicker(e.target.value.toUpperCase())}
                            placeholder="e.g. INFY"
                            style={styles.input}
                        />
                    </div>

                    <div style={styles.inputGroup}>
                        <label style={styles.controlLabel}>Exchange</label>
                        <select
                            value={market}
                            onChange={(e) => setMarket(e.target.value)}
                            style={styles.input}
                        >
                            <option value="NSE">NSE</option>
                            <option value="BSE">BSE</option>
                            <option value="NYSE">NYSE</option>
                            <option value="NASDAQ">NASDAQ</option>
                        </select>
                    </div>

                    <button
                        onClick={generate}
                        disabled={loading}
                        onMouseEnter={() => setIsHovered(true)}
                        onMouseLeave={() => setIsHovered(false)}
                        style={{
                            ...styles.button,
                            ...(loading ? styles.buttonDisabled : {}),
                            ...(isHovered && !loading ? styles.buttonHover : {})
                        }}
                    >
                        {loading ? "Generating..." : "Generate Report"}
                    </button>
                </div>
            </div>

            {loading && (
                <div style={styles.loadingBanner}>
                    The supervisor is running the agents and the report is
                    being assembled. This can take up to a minute...
                </div>
            )}

            {error && <div style={styles.errorBanner}>{error}</div>}

            {data && !report && (
                <div style={styles.errorBanner}>{data.message}</div>
            )}

            {report && (
                <div style={styles.results}>
                    {/* TITLE BAR */}
                    <div style={styles.titleBar}>
                        <div>
                            <h2 style={styles.reportTitle}>{report.meta.title}</h2>
                            <div style={styles.asOf}>
                                {report.meta.ticker} ({report.meta.market}) | Generated{" "}
                                {new Date(report.meta.generated_at).toLocaleString("en-IN")}
                            </div>
                        </div>

                        <div style={styles.titleActions}>
                            <span style={{ ...styles.badge, ...formatStatus(data.status).style }}>
                                {formatStatus(data.status).label}
                            </span>
                            <button
                                onClick={() => download("pdf")}
                                disabled={downloading !== ""}
                                style={styles.downloadButton}
                            >
                                {downloading === "pdf" ? "Preparing..." : "Download PDF"}
                            </button>
                            <button
                                onClick={() => download("markdown")}
                                disabled={downloading !== ""}
                                style={{ ...styles.downloadButton, ...styles.downloadAlt }}
                            >
                                {downloading === "markdown" ? "Preparing..." : "Download Markdown"}
                            </button>
                        </div>
                    </div>

                    {/* LEGEND */}
                    <div style={styles.legendBox}>
                        {report.legend.map((item) => (
                            <div key={item.kind} style={styles.legendItem}>
                                <KindBadge kind={item.kind} />
                                <span style={styles.legendText}>{item.meaning}</span>
                            </div>
                        ))}
                    </div>

                    {/* SECTIONS */}
                    {report.sections.map((sec) => (
                        <div key={sec.id} style={styles.card}>
                            <div style={styles.sectionHead}>
                                <h3 style={styles.sectionTitle}>{sec.title}</h3>
                                {sec.status !== "completed" && (
                                    <span style={{ ...styles.badge, ...styles.sevNeutral }}>
                                        {sec.status.replace("_", " ")}
                                    </span>
                                )}
                            </div>
                            {sec.blocks.map(renderBlock)}
                        </div>
                    ))}

                    <p style={styles.disclaimer}>{report.disclaimer}</p>
                </div>
            )}
        </div>
    );
};


const styles = {
    container: {
        padding: "32px 24px",
        maxWidth: "1280px",
        margin: "0 auto",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        width: "100%",
        boxSizing: "border-box",
        minHeight: "100vh"
    },
    header: { marginBottom: "24px" },
    heading: { fontSize: "26px", fontWeight: "700", margin: "0 0 6px 0", letterSpacing: "-0.02em", color: "#4C2365" },
    subtitle: { color: "#786B82", fontSize: "15px", margin: 0, lineHeight: "1.5" },
    card: {
        padding: "22px 24px",
        borderRadius: "14px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        boxShadow: "0 2px 8px rgba(76, 35, 101, 0.05)",
        marginBottom: "14px"
    },
    controlLabel: { display: "block", fontSize: "13px", fontWeight: "600", color: "#786B82", marginBottom: "6px" },
    textarea: {
        width: "100%",
        boxSizing: "border-box",
        padding: "12px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        fontFamily: "inherit",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        resize: "vertical"
    },
    exampleRow: { display: "flex", flexWrap: "wrap", gap: "8px", margin: "10px 0 16px 0" },
    exampleButton: {
        padding: "6px 12px",
        borderRadius: "999px",
        border: "1px solid #DCCBE7",
        backgroundColor: "#F7F2FA",
        color: "#5B3475",
        fontSize: "12px",
        cursor: "pointer"
    },
    controlBar: { display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "16px" },
    inputGroup: { display: "flex", flexDirection: "column" },
    input: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        color: "#30223A",
        backgroundColor: "#FAF7FC"
    },
    button: {
        padding: "11px 24px",
        borderRadius: "8px",
        border: "none",
        background: "linear-gradient(135deg, #4C2365, #7F5D99)",
        color: "#FFFFFF",
        fontSize: "14px",
        fontWeight: "600",
        cursor: "pointer",
        boxShadow: "0 4px 10px rgba(76, 35, 101, 0.18)"
    },
    buttonHover: { background: "linear-gradient(135deg, #3D1955, #6B408B)" },
    buttonDisabled: { background: "#C9BBD2", cursor: "not-allowed" },
    loadingBanner: {
        marginBottom: "14px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#F3EBF8",
        border: "1px solid #DCCBE7",
        color: "#5B3475",
        fontSize: "14px"
    },
    errorBanner: {
        marginBottom: "14px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#FFF1F2",
        border: "1px solid #F5C8CF",
        color: "#B4233A",
        fontSize: "14px"
    },
    results: { marginTop: "6px" },
    titleBar: {
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "space-between",
        alignItems: "center",
        gap: "14px",
        padding: "20px 24px",
        borderRadius: "14px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        marginBottom: "14px"
    },
    reportTitle: { fontSize: "22px", fontWeight: "700", margin: "0 0 4px 0", color: "#4C2365" },
    titleActions: { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px" },
    downloadButton: {
        padding: "9px 18px",
        borderRadius: "8px",
        border: "none",
        background: "linear-gradient(135deg, #4C2365, #7F5D99)",
        color: "#FFFFFF",
        fontSize: "13px",
        fontWeight: "600",
        cursor: "pointer",
        boxShadow: "0 3px 8px rgba(76, 35, 101, 0.15)"
    },
    downloadAlt: { backgroundColor: "#F7F2FA", color: "#ffffff", border: "1px solid #DCCBE7" },
    legendBox: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
        gap: "12px",
        padding: "16px 20px",
        borderRadius: "14px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        marginBottom: "14px"
    },
    legendItem: { display: "flex", flexDirection: "column", gap: "6px", alignItems: "flex-start" },
    legendText: { fontSize: "12px", color: "#786B82", lineHeight: "1.5" },
    sectionHead: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px", paddingBottom: "10px", borderBottom: "1px solid #F0E9F4" },
    sectionTitle: { fontSize: "18px", fontWeight: "700", margin: 0, color: "#4C2365" },
    tableWrap: { overflowX: "auto", marginBottom: "14px" },
    table: { width: "100%", borderCollapse: "collapse", fontSize: "13px" },
    th: { textAlign: "left", padding: "8px 10px", backgroundColor: "#4C2365", color: "#FFFFFF", fontSize: "12px", fontWeight: "600" },
    td: { padding: "8px 10px", borderBottom: "1px solid #F0E9F4", verticalAlign: "top", color: "#5B3475", lineHeight: "1.45" },
    asOf: { fontSize: "12px", color: "#93839D", marginTop: "2px", lineHeight: "1.5" },
    paragraph: { fontSize: "14px", color: "#5B3475", lineHeight: "1.6", margin: "6px 0 12px 0" },
    listBlock: { marginBottom: "14px" },
    listTitle: { fontSize: "14px", fontWeight: "700", margin: "4px 0 8px 0", color: "#4C2365" },
    list: { margin: "4px 0 0 0", paddingLeft: "20px", fontSize: "14px", lineHeight: "1.6", color: "#5B3475" },
    notice: { padding: "10px 14px", borderRadius: "10px", fontSize: "13px", marginBottom: "12px", lineHeight: "1.5" },
    noticeInfo: { backgroundColor: "#F3EBF8", border: "1px solid #DCCBE7", color: "#5B3475" },
    noticeWarn: { backgroundColor: "#FFF9E9", border: "1px solid #FDE3A7", color: "#92400E" },
    kindBadge: { display: "inline-block", padding: "2px 8px", borderRadius: "6px", fontSize: "10px", fontWeight: "800", letterSpacing: "0.03em", whiteSpace: "nowrap" },
    kindFact: { backgroundColor: "#DCFCE7", color: "#15803D" },
    kindCalc: { backgroundColor: "#EDE2F4", color: "#4C2365" },
    kindAi: { backgroundColor: "#FFEDD5", color: "#C2410C" },
    badge: { padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: "700", whiteSpace: "nowrap" },
    sevHigh: { backgroundColor: "#FEE2E2", color: "#DC2626" },
    sevMedium: { backgroundColor: "#FEF3C7", color: "#B45309" },
    sevLow: { backgroundColor: "#DCFCE7", color: "#15803D" },
    sevNeutral: { backgroundColor: "#F3EBF8", color: "#5B3475" },
    newsRow: { display: "flex", gap: "12px", alignItems: "flex-start", padding: "10px 0", borderBottom: "1px solid #F0E9F4" },
    newsTitle: { fontSize: "14px", fontWeight: "600", color: "#4C2365" },
    link: { color: "#6B3B88", textDecoration: "none", fontWeight: "600" },
    conflictBox: { padding: "6px 0" },
    conflictItem: { padding: "12px 16px", borderRadius: "10px", backgroundColor: "#FFF9E9", border: "1px solid #FDE3A7", marginBottom: "10px" },
    conflictHead: { display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "14px", color: "#92400E" },
    disclaimer: { marginTop: "16px", fontSize: "12px", color: "#A99AB2", lineHeight: "1.6" }
};

export default ReportGenerator;
