"use client";
import { Segment, BrollOpportunity } from "@/types/project";
import { api } from "@/lib/api";
import { useState } from "react";
import { EngagementRing } from "./EngagementRing";
import { BrollConsistencyBadge } from "./BrollConsistencyBadge";
import { RefinePrompt } from "./RefinePrompt";

interface Props {
  videoId: string;
  segment: Segment | null;
  onRefresh: () => void;
}

const TYPE_COLORS: Record<string, string> = {
  hook: "var(--accent-violet)",
  cta: "var(--accent-teal)",
  conflict: "var(--accent-amber)",
  reveal: "var(--accent-blue)",
  filler: "var(--text-muted)",
  transition: "var(--border-strong)",
};

export function IntelligencePanel({ videoId, segment, onRefresh }: Props) {
  if (!segment) {
    return (
      <div style={{ padding: 20, color: "var(--text-muted)", fontSize: 12, lineHeight: 1.6 }}>
        Click a segment on the timeline to inspect it.
      </div>
    );
  }

  return (
    <div style={{ padding: "16px", display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
      {/* Header */}
      <div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
          {segment.segment_type && (
            <span style={{
              fontSize: 10,
              fontWeight: 700,
              color: TYPE_COLORS[segment.segment_type] ?? "var(--accent-blue)",
              background: `${TYPE_COLORS[segment.segment_type] ?? "var(--accent-blue)"}18`,
              borderRadius: 4,
              padding: "2px 7px",
              textTransform: "uppercase",
              letterSpacing: "0.05em",
            }}>
              {segment.segment_type}
            </span>
          )}
          <span style={{ fontSize: 11, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>
            {formatTime(segment.start)} → {formatTime(segment.end)}
          </span>
        </div>
        <p style={{ fontSize: 13, color: "var(--text-body)", lineHeight: 1.5, margin: 0 }}>
          "{segment.text}"
        </p>
      </div>

      {/* Scores: ring + bars */}
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
          <EngagementRing score={segment.engagement_score ?? 0} size={44} />
          <span style={{ fontSize: 9, color: "var(--text-muted)" }}>Engagement</span>
        </div>
        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 8, paddingTop: 4 }}>
          <ScoreBar label="Semantic density" value={segment.semantic_density ?? 0} color="var(--accent-blue)" />
          <ScoreBar label="Energy" value={segment.energy ?? 0} color="var(--accent-amber)" />
        </div>
      </div>

      {/* Metadata chips */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {(["emotion", "pacing", "speaker"] as const).map((key) => {
          const val = (segment as unknown as Record<string, unknown>)[key];
          if (!val) return null;
          return (
            <div key={key} style={{
              fontSize: 11,
              background: "var(--elevated)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 5,
              padding: "3px 8px",
              color: "var(--text-muted)",
            }}>
              <span style={{ color: "var(--text-body)" }}>{key}:</span> {String(val)}
            </div>
          );
        })}
      </div>

      {/* B-roll opportunities */}
      {(segment.broll_opportunities?.length ?? 0) > 0 && (
        <div>
          <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-muted)", marginBottom: 8, textTransform: "uppercase", letterSpacing: "0.05em" }}>
            B-roll opportunities
          </div>
          {segment.broll_opportunities!.map((opp, i) => (
            <BrollCard
              key={i}
              videoId={videoId}
              segmentIndex={segment.id}
              oppIndex={i}
              opp={opp}
              onRefresh={onRefresh}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function BrollCard({ videoId, segmentIndex, oppIndex, opp, onRefresh }: {
  videoId: string;
  segmentIndex: number;
  oppIndex: number;
  opp: BrollOpportunity;
  onRefresh: () => void;
}) {
  const [generating, setGenerating] = useState(false);
  const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

  async function generate() {
    setGenerating(true);
    try {
      await api.post(`/api/broll/${videoId}/generate`, {
        segment_index: segmentIndex,
        opportunity_index: oppIndex,
        override_prompt: null,
      });
      await new Promise((r) => setTimeout(r, 3000));
      onRefresh();
    } finally {
      setGenerating(false);
    }
  }

  return (
    <div style={{
      background: "var(--elevated)",
      border: "1px solid var(--border-subtle)",
      borderRadius: 7,
      padding: "10px",
      marginBottom: 8,
    }}>
      <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 4, fontFamily: "var(--font-ibm-mono, monospace)" }}>
        {formatTime(opp.timestamp_start)} – {formatTime(opp.timestamp_end)}
      </div>
      <div style={{ fontSize: 12, color: "var(--text-body)", marginBottom: 6 }}>{opp.concept}</div>

      {opp.generated_url ? (
        <div>
          <img
            src={opp.generated_url.startsWith("/") ? `${BASE}${opp.generated_url}` : opp.generated_url}
            alt={opp.concept}
            style={{ width: "100%", borderRadius: 5, aspectRatio: "9/16", objectFit: "cover" }}
          />
          <BrollConsistencyBadge composedPrompt={opp.composed_prompt} qc={opp.qc} />
          <div style={{ marginTop: 8 }}>
            <RefinePrompt
              videoId={videoId}
              segmentIndex={segmentIndex}
              opportunityIndex={oppIndex}
              onGenerated={onRefresh}
            />
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <button
            onClick={generate}
            disabled={generating}
            style={{
              width: "100%",
              background: "rgba(123,92,240,0.12)",
              border: "1px solid var(--accent-violet)",
              borderRadius: 5,
              padding: "6px",
              fontSize: 11,
              fontWeight: 600,
              color: "var(--accent-violet)",
              cursor: generating ? "not-allowed" : "pointer",
              opacity: generating ? 0.7 : 1,
            }}
          >
            {generating ? "Generating…" : "Generate b-roll"}
          </button>
          <RefinePrompt
            videoId={videoId}
            segmentIndex={segmentIndex}
            opportunityIndex={oppIndex}
            onGenerated={onRefresh}
          />
        </div>
      )}
    </div>
  );
}

function ScoreBar({ label, value, color }: { label: string; value: number; color: string }) {
  const pct = Math.round(value * 100);
  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
        <span style={{ fontSize: 10, color: "var(--text-muted)" }}>{label}</span>
        <span style={{ fontSize: 10, color, fontWeight: 600 }}>{pct}%</span>
      </div>
      <div style={{ height: 3, background: "var(--border-subtle)", borderRadius: 2 }}>
        <div style={{ width: `${pct}%`, height: "100%", background: color, borderRadius: 2 }} />
      </div>
    </div>
  );
}

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = (s % 60).toFixed(1);
  return `${m}:${sec.toString().padStart(4, "0")}`;
}
