"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { api } from "@/lib/api";

interface Analytics {
  projects: { total: number; pipeline_a: number; pipeline_b: number };
  videos: { total: number; ready: number; draft: number; analysed: number };
  intelligence: {
    avg_engagement: number | null;
    avg_semantic_density: number | null;
    hook_strength: number | null;
    sample_segments: number;
    top_emotion: string | null;
  };
  broll: {
    total_opportunities: number;
    generated: number;
    qc_pass_rate: number | null;
  };
  segment_types: Record<string, number>;
  creator_memory_count: number;
}

interface Memory {
  id: string;
  key: string;
  value: Record<string, unknown>;
  category: string;
  note: string | null;
  updated_at: string;
}

const CATEGORY_COLOR: Record<string, string> = {
  performance: "var(--accent-teal)",
  content: "var(--accent-blue)",
  style: "var(--accent-violet)",
  preference: "var(--accent-amber)",
  general: "var(--text-muted)",
};

function pct(v: number | null | undefined): string {
  if (v == null) return "—";
  return `${Math.round(v * 100)}%`;
}

function memoryValue(m: Memory): string {
  const v = m.value;
  if (typeof v.v === "number") return pct(v.v as number);
  if (typeof v.v === "string") return v.v as string;
  return JSON.stringify(v).slice(0, 60);
}

export default function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [loading, setLoading] = useState(true);
  const [deletingKey, setDeletingKey] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<Analytics>("/api/analytics"),
      api.get<Memory[]>("/api/memory"),
    ])
      .then(([a, m]) => { setAnalytics(a); setMemories(m); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function deleteMemory(key: string) {
    setDeletingKey(key);
    try {
      await api.delete(`/api/memory/${encodeURIComponent(key)}`);
      setMemories((prev) => prev.filter((m) => m.key !== key));
    } finally {
      setDeletingKey(null);
    }
  }

  const a = analytics;
  const totalProjects = a?.projects.total ?? 0;

  const statCards = [
    { label: "Total projects", value: a?.projects.total ?? "—", color: "var(--accent-blue)" },
    { label: "Total videos", value: a?.videos.total ?? "—", color: "var(--accent-violet)" },
    { label: "Ready / exported", value: a?.videos.ready ?? "—", color: "var(--accent-teal)" },
    { label: "Analysed videos", value: a?.videos.analysed ?? "—", color: "var(--accent-amber)" },
  ];

  const memoriesByCategory = memories.reduce<Record<string, Memory[]>>((acc, m) => {
    (acc[m.category] ??= []).push(m);
    return acc;
  }, {});

  return (
    <AppShell>
      <div>
        <div style={{ marginBottom: 24 }}>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: "0 0 4px" }}>
            Analytics
          </h1>
          <p style={{ fontSize: 13, color: "var(--text-muted)", margin: 0 }}>
            Real-time intelligence from {a?.intelligence.sample_segments ?? "—"} analysed segments.
          </p>
        </div>

        {/* Stat cards */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 40 }}>
          {statCards.map((s) => (
            <div key={s.label} style={{
              background: "var(--surface)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 10,
              padding: "20px",
            }}>
              <div style={{ fontSize: 28, fontWeight: 700, color: s.color, marginBottom: 6 }}>
                {loading ? "—" : s.value}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{s.label}</div>
            </div>
          ))}
        </div>

        {/* Middle row */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24, marginBottom: 32 }}>

          {/* Pipeline split */}
          <div style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, padding: "20px" }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 16 }}>Pipeline split</div>
            {[
              { label: "Pipeline A — Script → Video", count: a?.projects.pipeline_a ?? 0, color: "var(--accent-violet)" },
              { label: "Pipeline B — Footage → Reel", count: a?.projects.pipeline_b ?? 0, color: "var(--accent-teal)" },
            ].map((row) => {
              const pctVal = totalProjects ? Math.round((row.count / totalProjects) * 100) : 0;
              return (
                <div key={row.label} style={{ marginBottom: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                    <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{row.label}</span>
                    <span style={{ fontSize: 12, color: row.color, fontWeight: 600 }}>{row.count}</span>
                  </div>
                  <div style={{ height: 5, background: "var(--border-subtle)", borderRadius: 3 }}>
                    <div style={{ width: `${pctVal}%`, height: "100%", background: row.color, borderRadius: 3 }} />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Intelligence averages — real data */}
          <div style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, padding: "20px" }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 16 }}>Intelligence averages</div>
            {[
              { label: "Avg engagement score", value: pct(a?.intelligence.avg_engagement), color: "var(--accent-teal)" },
              { label: "Avg semantic density", value: pct(a?.intelligence.avg_semantic_density), color: "var(--accent-blue)" },
              { label: "Hook strength", value: pct(a?.intelligence.hook_strength), color: "var(--accent-violet)" },
              { label: "Top emotion", value: a?.intelligence.top_emotion ?? "—", color: "var(--accent-amber)" },
            ].map((m) => (
              <div key={m.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{m.label}</span>
                <span style={{ fontSize: 13, fontWeight: 600, color: m.color }}>{loading ? "—" : m.value}</span>
              </div>
            ))}
            {(a?.intelligence.sample_segments ?? 0) === 0 && !loading && (
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 8, lineHeight: 1.5 }}>
                Upload and analyse videos to see real scores.
              </div>
            )}
          </div>
        </div>

        {/* B-roll + Segment type row */}
        {a && (a.broll.total_opportunities > 0 || Object.keys(a.segment_types).length > 0) && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 24, marginBottom: 32 }}>

            {/* B-roll stats */}
            <div style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, padding: "20px" }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 16 }}>B-roll generation</div>
              {[
                { label: "Opportunities identified", value: String(a.broll.total_opportunities) },
                { label: "Images generated", value: String(a.broll.generated) },
                { label: "Vision QC pass rate", value: a.broll.qc_pass_rate != null ? pct(a.broll.qc_pass_rate) : "—" },
              ].map((row) => (
                <div key={row.label} style={{ display: "flex", justifyContent: "space-between", marginBottom: 10 }}>
                  <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{row.label}</span>
                  <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)", fontFamily: "var(--font-ibm-mono, monospace)" }}>{row.value}</span>
                </div>
              ))}
            </div>

            {/* Segment type distribution */}
            <div style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, padding: "20px" }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 16 }}>Segment types</div>
              {Object.entries(a.segment_types)
                .sort((x, y) => y[1] - x[1])
                .map(([type, count]) => {
                  const total = Object.values(a.segment_types).reduce((s, n) => s + n, 0) || 1;
                  const pctVal = Math.round((count / total) * 100);
                  return (
                    <div key={type} style={{ marginBottom: 8 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                        <span style={{ fontSize: 11, color: "var(--text-muted)", textTransform: "capitalize" }}>{type}</span>
                        <span style={{ fontSize: 11, color: "var(--text-primary)", fontFamily: "var(--font-ibm-mono, monospace)" }}>{count}</span>
                      </div>
                      <div style={{ height: 3, background: "var(--border-subtle)", borderRadius: 2 }}>
                        <div style={{ width: `${pctVal}%`, height: "100%", background: "var(--accent-blue)", borderRadius: 2 }} />
                      </div>
                    </div>
                  );
                })}
            </div>
          </div>
        )}

        {/* Creator Memory panel */}
        <div style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, marginBottom: 32 }}>
          <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div>
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>Creator Memory</span>
              <span style={{ fontSize: 11, color: "var(--text-muted)", marginLeft: 8 }}>
                {memories.length} entries — learned from your videos
              </span>
            </div>
          </div>

          {memories.length === 0 && !loading && (
            <div style={{ padding: "32px", textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>
              No memories yet. Analyse a video to start building your creator profile.
            </div>
          )}

          {Object.entries(memoriesByCategory).map(([category, items]) => (
            <div key={category}>
              <div style={{ padding: "8px 20px", background: "var(--elevated)", borderBottom: "1px solid var(--border-subtle)" }}>
                <span style={{ fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em", color: CATEGORY_COLOR[category] ?? "var(--text-muted)" }}>
                  {category}
                </span>
              </div>
              {items.map((m) => (
                <div key={m.key} style={{
                  display: "flex", alignItems: "flex-start", justifyContent: "space-between",
                  padding: "12px 20px", borderBottom: "1px solid var(--border-subtle)",
                  gap: 12,
                }}>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 12, color: "var(--text-primary)", fontFamily: "var(--font-ibm-mono, monospace)", marginBottom: 2 }}>
                      {m.key}
                    </div>
                    {m.note && (
                      <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{m.note}</div>
                    )}
                  </div>
                  <div style={{ display: "flex", alignItems: "center", gap: 12, flexShrink: 0 }}>
                    <span style={{ fontSize: 13, fontWeight: 600, color: CATEGORY_COLOR[category] ?? "var(--text-primary)" }}>
                      {memoryValue(m)}
                    </span>
                    <button
                      onClick={() => deleteMemory(m.key)}
                      disabled={deletingKey === m.key}
                      title="Delete memory"
                      style={{
                        background: "none", border: "none", cursor: "pointer",
                        color: "var(--text-muted)", fontSize: 13, padding: "2px 4px",
                        opacity: deletingKey === m.key ? 0.4 : 1,
                      }}
                    >
                      ×
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
