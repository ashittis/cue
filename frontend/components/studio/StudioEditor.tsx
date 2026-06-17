"use client";
import { useState } from "react";
import { ProjectVideo, Segment } from "@/types/project";
import { PhonePreview } from "./PhonePreview";
import { WaveformTimeline } from "./WaveformTimeline";
import { IntelligencePanel } from "./IntelligencePanel";
import { ProcessingLog } from "./ProcessingLog";
import { VoicePanel } from "./VoicePanel";
import { ScriptGenerator } from "./ScriptGenerator";
import { ControlToggles } from "./ControlToggles";
import { DurationSlider } from "./DurationSlider";
import { useTimelineStore } from "@/store/timeline";

type RightPanel = "intelligence" | "script" | "voice" | "log";

interface Props {
  video: ProjectVideo;
  onRefresh: () => void;
  pipelineType?: "A" | "B";
}

export function StudioEditor({ video, onRefresh, pipelineType = "B" }: Props) {
  const [currentTime, setCurrentTime] = useState(0);
  const [seekTo, setSeekTo] = useState<number | undefined>(undefined);
  const [selectedSegmentId, setSelectedSegmentId] = useState<number | null>(null);
  const [rightPanel, setRightPanel] = useState<RightPanel>("intelligence");
  const [showPreview, setShowPreview] = useState(false);
  const { zoom, setZoom, showFillers, showBroll } = useTimelineStore();

  const segments: Segment[] = video.segments ?? [];
  const duration = segments.length > 0 ? Math.max(...segments.map((s) => s.end)) : 60;
  const selectedSegment = segments.find((s) => s.id === selectedSegmentId) ?? null;
  const fullText = video.transcript?.text ?? "";

  function handleSeek(t: number) {
    setSeekTo(t);
    const seg = segments.find((s) => s.start <= t && s.end >= t);
    if (seg) setSelectedSegmentId(seg.id);
  }

  const PANELS: { id: RightPanel; label: string }[] = [
    ...(pipelineType === "A" ? [{ id: "script" as RightPanel, label: "Script" }] : []),
    { id: "intelligence", label: "Intelligence" },
    { id: "voice", label: "Voice" },
    { id: "log", label: "Log" },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflow: "hidden" }}>
      {/* Toolbar */}
      <div style={{
        height: 44,
        borderBottom: "1px solid var(--border-subtle)",
        display: "flex",
        alignItems: "center",
        padding: "0 16px",
        gap: 0,
        flexShrink: 0,
      }}>
        {/* Left: metadata */}
        <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>
          {video.title}
        </span>
        <span style={{ fontSize: 10, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)", marginLeft: 10 }}>
          {segments.length} segments · {duration.toFixed(1)}s
        </span>

        <button
          onClick={() => setShowPreview((v) => !v)}
          style={{
            marginLeft: 12,
            padding: "3px 9px",
            fontSize: 11,
            fontWeight: 500,
            borderRadius: 5,
            border: `1px solid ${showPreview ? "var(--accent-blue)60" : "var(--border-subtle)"}`,
            background: showPreview ? "var(--accent-blue)18" : "transparent",
            color: showPreview ? "var(--accent-blue)" : "var(--text-muted)",
            cursor: "pointer",
            transition: "all 0.15s",
          }}
        >
          Preview
        </button>

        {/* Spacer */}
        <div style={{ flex: 1 }} />

        {/* Right: track toggles */}
        <ControlToggles />

        <div style={{ width: 1, height: 18, background: "var(--border-subtle)", margin: "0 10px" }} />

        {/* Target duration */}
        <DurationSlider />

        <div style={{ width: 1, height: 18, background: "var(--border-subtle)", margin: "0 10px" }} />

        {/* Zoom controls */}
        <div style={{ display: "flex", alignItems: "center", gap: 2 }}>
          <button
            onClick={() => setZoom(zoom - 0.5)}
            disabled={zoom <= 0.5}
            style={{
              width: 24, height: 24,
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 16, lineHeight: 1,
              background: "none",
              border: "1px solid var(--border-subtle)",
              borderRadius: 4,
              color: zoom <= 0.5 ? "var(--text-disabled, #555)" : "var(--text-muted)",
              cursor: zoom <= 0.5 ? "default" : "pointer",
            }}
          >
            −
          </button>
          <span style={{ fontSize: 10, color: "var(--text-muted)", minWidth: 30, textAlign: "center", fontFamily: "var(--font-ibm-mono, monospace)" }}>
            {zoom.toFixed(1)}×
          </span>
          <button
            onClick={() => setZoom(zoom + 0.5)}
            disabled={zoom >= 8}
            style={{
              width: 24, height: 24,
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 16, lineHeight: 1,
              background: "none",
              border: "1px solid var(--border-subtle)",
              borderRadius: 4,
              color: zoom >= 8 ? "var(--text-disabled, #555)" : "var(--text-muted)",
              cursor: zoom >= 8 ? "default" : "pointer",
            }}
          >
            +
          </button>
        </div>

        {/* Re-analyse button */}
        {video.source_file_path && (
          <button
            onClick={async () => {
              try {
                await fetch(
                  `${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}/api/analyse/${video.id}`,
                  { method: "POST" }
                );
                onRefresh();
              } catch {}
            }}
            style={{
              marginLeft: 10,
              background: "none",
              border: "1px solid var(--border-subtle)",
              borderRadius: 5,
              padding: "4px 10px",
              fontSize: 11,
              color: "var(--text-muted)",
              cursor: "pointer",
            }}
          >
            Re-analyse
          </button>
        )}
      </div>

      {/* 3-panel body */}
      <div style={{ flex: 1, display: "flex", overflow: "hidden" }}>

        {/* Left: Phone preview (toggled via toolbar) */}
        {showPreview && (
          <div style={{ width: 240, borderRight: "1px solid var(--border-subtle)", flexShrink: 0 }}>
            <PhonePreview video={video} onTimeUpdate={setCurrentTime} seekTo={seekTo} />
          </div>
        )}

        {/* Center: Transcript + timeline */}
        <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>
          <div style={{ flex: 1, overflowY: "auto", padding: "16px" }}>
            {segments.length === 0 ? (
              <div style={{ color: "var(--text-muted)", fontSize: 13, lineHeight: 1.7 }}>
                No segments yet. The upload step will transcribe and analyse your video automatically.
              </div>
            ) : (
              segments.map((seg) => (
                <div
                  key={seg.id}
                  onClick={() => setSelectedSegmentId(seg.id)}
                  style={{
                    padding: "8px 10px",
                    borderRadius: 6,
                    marginBottom: 4,
                    cursor: "pointer",
                    background: selectedSegmentId === seg.id ? "var(--elevated)" : "transparent",
                    border: `1px solid ${selectedSegmentId === seg.id ? "var(--border-strong)" : "transparent"}`,
                    transition: "all 0.1s",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 3 }}>
                    <span style={{ fontSize: 9, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>
                      {formatTime(seg.start)}
                    </span>
                    {seg.segment_type && (
                      <span style={{ fontSize: 9, fontWeight: 700, color: "var(--accent-blue)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                        {seg.segment_type}
                      </span>
                    )}
                    {seg.engagement_score !== undefined && <EngagementDot score={seg.engagement_score} />}
                  </div>
                  <p style={{ fontSize: 13, color: "var(--text-body)", margin: 0, lineHeight: 1.5 }}>
                    {seg.text}
                  </p>
                </div>
              ))
            )}
          </div>

          {/* SVG Timeline — hidden until a file is uploaded */}
          {(!!video.source_file_path || segments.length > 0) && (
          <div style={{ flexShrink: 0 }}>
            <WaveformTimeline
              videoId={video.id}
              segments={segments}
              currentTime={currentTime}
              duration={duration}
              onSeek={handleSeek}
              selectedSegmentId={selectedSegmentId}
              onSelectSegment={setSelectedSegmentId}
              showFillers={showFillers}
              showBroll={showBroll}
              zoom={zoom}
            />
          </div>
          )}
        </div>

        {/* Right: tabbed panel */}
        <div style={{ width: 288, borderLeft: "1px solid var(--border-subtle)", flexShrink: 0, display: "flex", flexDirection: "column" }}>
          {/* Right panel tabs */}
          <div style={{
            display: "flex",
            borderBottom: "1px solid var(--border-subtle)",
            flexShrink: 0,
          }}>
            {PANELS.map((p) => (
              <button
                key={p.id}
                onClick={() => setRightPanel(p.id)}
                style={{
                  flex: 1,
                  padding: "8px 4px",
                  fontSize: 11,
                  fontWeight: rightPanel === p.id ? 600 : 400,
                  color: rightPanel === p.id ? "var(--text-primary)" : "var(--text-muted)",
                  background: "none",
                  border: "none",
                  borderBottom: rightPanel === p.id ? "2px solid var(--accent-blue)" : "2px solid transparent",
                  cursor: "pointer",
                }}
              >
                {p.label}
              </button>
            ))}
          </div>

          {/* Panel content */}
          <div style={{ flex: 1, overflow: "hidden" }}>
            {rightPanel === "script" && (
              <ScriptGenerator videoId={video.id} onRenderStarted={onRefresh} />
            )}
            {rightPanel === "intelligence" && (
              <IntelligencePanel videoId={video.id} segment={selectedSegment} onRefresh={onRefresh} />
            )}
            {rightPanel === "voice" && (
              <VoicePanel videoId={video.id} transcript={fullText} />
            )}
            {rightPanel === "log" && (
              <ProcessingLog videoId={video.id} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function EngagementDot({ score }: { score: number }) {
  const color = score > 0.75 ? "var(--accent-teal)" : score > 0.5 ? "var(--accent-amber)" : "var(--destructive)";
  return <div style={{ width: 6, height: 6, borderRadius: "50%", background: color }} />;
}

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}
