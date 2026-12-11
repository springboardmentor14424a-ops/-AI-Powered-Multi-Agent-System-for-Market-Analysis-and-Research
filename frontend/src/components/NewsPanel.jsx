import { useEffect, useState } from "react";
import { api } from "../api";

const COLORS = {
  Positive: "#22c55e",
  Negative: "#ef4444",
  Neutral: "#94a3b8",
  Mixed: "#f59e0b",
};

function Badge({ label }) {
  const color = COLORS[label] || COLORS.Neutral;
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        color,
        border: `1px solid ${color}`,
        background: "rgba(148, 163, 184, 0.08)",
        whiteSpace: "nowrap",
      }}
    >
      {label}
    </span>
  );
}

function formatDate(value) {
  if (!value) return "Date not available";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export default function NewsPanel({ ticker }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!ticker) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    setData(null);

    api(`/stocks/${encodeURIComponent(ticker)}/news-analysis`)
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [ticker]);

  const box = { marginTop: 24 };
  const card = {
    padding: "12px 14px",
    borderRadius: 10,
    border: "1px solid rgba(148, 163, 184, 0.25)",
    marginBottom: 10,
  };
  const small = { fontSize: 13, opacity: 0.8 };

  if (loading) return <div style={box}>Loading news and sentiment...</div>;
  if (error) return <div style={box}>News analysis: {error}</div>;
  if (!data) return null;

  const announcements = data.announcements || [];

  return (
    <div style={box}>
      <h3 style={{ marginBottom: 8 }}>News and sentiment</h3>

      <div style={{ ...card, display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
        <span>Overall sentiment:</span>
        <Badge label={data.overall_sentiment} />
        <span style={small}>
          Positive {data.sentiment_counts.Positive} | Negative {data.sentiment_counts.Negative} |
          Neutral {data.sentiment_counts.Neutral} | Stories {data.news_count}
        </span>
      </div>

      <h4 style={{ margin: "16px 0 8px" }}>Key corporate events</h4>
      {data.key_events.length === 0 && <div style={small}>No major corporate events found in recent news.</div>}
      {data.key_events.map((s, i) => (
        <div key={"event" + i} style={card}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
            <Badge label={s.sentiment} />
            <span style={{ ...small, fontWeight: 600 }}>{s.event_type}</span>
            {s.uncertain && <span style={{ ...small, color: COLORS.Mixed }}>Unconfirmed</span>}
          </div>
          <a href={s.link} target="_blank" rel="noopener noreferrer">{s.title}</a>
          <div style={small}>{s.source} | {formatDate(s.date)}</div>
          <div style={{ ...small, marginTop: 4 }}>Why it matters: {s.why_it_matters}</div>
        </div>
      ))}

      <h4 style={{ margin: "16px 0 8px" }}>Official company announcements (NSE)</h4>
      {data.announcements_status !== "ok" && (
        <div style={small}>
          {data.announcements_note || "Official announcements are not available for this stock."}
        </div>
      )}
      {data.announcements_status === "ok" && announcements.length === 0 && (
        <div style={small}>No recent official announcements found.</div>
      )}
      {announcements.map((a, i) => (
        <div key={"ann" + i} style={card}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
            <Badge label={a.sentiment} />
            <span style={{ ...small, fontWeight: 600 }}>{a.event_type}</span>
          </div>
          <div style={{ fontWeight: 600 }}>{a.subject || "Announcement"}</div>
          {a.summary && <div style={{ ...small, marginTop: 4 }}>{a.summary}</div>}
          <div style={small}>
            {formatDate(a.date)}
            {a.link && (
              <>
                {" | "}
                <a href={a.link} target="_blank" rel="noopener noreferrer">View filing (PDF)</a>
              </>
            )}
          </div>
          <div style={{ ...small, marginTop: 4 }}>Why it matters: {a.why_it_matters}</div>
        </div>
      ))}
      {data.announcements_status === "ok" && (
        <div style={small}>Source: {data.announcements_source}.</div>
      )}

      <h4 style={{ margin: "16px 0 8px" }}>Conflicting or uncertain information</h4>
      {data.conflicts.length === 0 && data.uncertain_reports.length === 0 && (
        <div style={small}>No conflicting or uncertain reports found.</div>
      )}
      {data.conflicts.map((c, i) => (
        <div key={"conflict" + i} style={card}>{c}</div>
      ))}
      {data.uncertain_reports.length > 0 && (
        <div style={card}>
          <div style={{ ...small, marginBottom: 6 }}>
            These stories use wording that suggests the news is not confirmed yet:
          </div>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {data.uncertain_reports.map((t, i) => (
              <li key={"unc" + i} style={small}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      <h4 style={{ margin: "16px 0 8px" }}>All recent stories</h4>
      {data.stories.map((s, i) => (
        <div key={"story" + i} style={card}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
            <Badge label={s.sentiment} />
            <span style={small}>{s.event_type}</span>
          </div>
          <a href={s.link} target="_blank" rel="noopener noreferrer">{s.title}</a>
          <div style={small}>{s.source} | {formatDate(s.date)}</div>
        </div>
      ))}

      <div style={{ ...small, marginTop: 8 }}>
        Source: {data.source}. Sentiment is estimated from keywords in the headline and summary, so it is a
        simple guide and not investment advice.
      </div>
    </div>
  );
}
