"use client";
import { useEffect, useState } from "react";
import { ProjectVideo, Segment } from "@/types/project";
import { PhonePreview } from "./PhonePreview";
import { PreviewPlayer } from "./PreviewPlayer";
import { WaveformTimeline } from "./WaveformTimeline";
import { Timeline } from "./Timeline";
import { IntelligencePanel } from "./IntelligencePanel";
import { ProcessingLog } from "./ProcessingLog";
import { VoicePanel } from "./VoicePanel";
import { ScriptGenerator } from "./ScriptGenerator";
import { ClipStoryboardPanel } from "./ClipStoryboardPanel";
import { ControlToggles } from "./ControlToggles";
import { DurationSlider } from "./DurationSlider";
import { useTimelineStore } from "@/store/timeline";
import { useEdlStore } from "@/store/edl";
import { EditorToolbar } from "./EditorToolbar";
import { SuggestionPanel } from "./SuggestionPanel";
import { ClipInspector } from "./ClipInspector";
import { OverlayInspector } from "./OverlayInspector";
import { CleanupPanel } from "./CleanupPanel";

type RightPanel = "intelligence" | "script" | "voice" | "log" | "cleanup" | "clip";

interface Props {
  video: ProjectVideo;
  onRefresh: () => void;
  pipelineType?: "A" | "B";
}

export function StudioEditor({ video, onRefresh, pipelineType = "B" }: Props) {
  const [currentTime, setCurrentTime] = useState(0);
  const [seekTo, setSeekTo] = useState<number | undefined>(undefined);
  const [selectedSegmentId, setSelectedSegmentId] = useState<number | null>(null);
  const [rightPanel, setRightPanel] = useState<RightPanel>(pipelineType === "A" ? "script" : "intelligence");
  const { zoom, setZoom, showFillers, showBroll } = useTimelineStore();

  const segments: Segment[] = video.segments ?? [];
  const duration = segments.length > 0 ? Math.max(...segments.map((s) => s.end)) : 60;
  const selectedSegment = segments.find((s) => s.id === selectedSegmentId) ?? null;
  const fullText = video.transcript?.text ?? "";

  // Pipeline B becomes the editable EDL editor once there's footage to edit; generated
  // (cinematic) content opens in the same editor once its EDL exists (after render).
  const useEdl = (pipelineType === "B" && (!!video.source_file_path || segments.length > 0))
    || !!video.has_edl;
  const [showPreview, setShowPreview] = useState(useEdl);
  const loadEdl = useEdlStore((s) => s.load);
  const resetEdl = useEdlStore((s) => s.reset);
  const edl = useEdlStore((s) => s.edl);
  const selectedSuggestionId = useEdlStore((s) => s.selectedSuggestionId);
  const selectedItemId = useEdlStore((s) => s.selectedItemId);
  const selectedOverlayId = useEdlStore((s) => s.selectedOverlayId);

  useEffect(() => {
    if (!useEdl) return;
    loadEdl(video.id);
    return () => resetEdl();
  }, [useEdl, video.id, loadEdl, resetEdl]);

  function handleSeek(t: number) {
    setSeekTo(t);
    const seg = segments.find((s) => s.start <= t && s.end >= t);
    if (seg) setSelectedSegmentId(seg.id);
  }

  const PANELS: { id: RightPanel; label: string }[] = [
    ...(pipelineType === "A" ? [{ id: "script" as RightPanel, label: "Script" }] : []),
    { id: "intelligence", label: "Intelligence" },
    ...(pipelineType === "B" ? [{ id: "clip" as RightPanel, label: "Storyboard" }] : []),
    ...(pipelineType === "B" ? [{ id: "cleanup" as RightPanel, label: "Cleanup" }] : []),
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

        {/* Right: EDL editor controls (Pipeline B) or analysis toggles (Pipeline A) */}
        {useEdl ? (
          <EditorToolbar />
        ) : (
          <>
            <ControlToggles />
            <div style={{ width: 1, height: 18, background: "var(--border-subtle)", margin: "0 10px" }} />
            <DurationSlider />
          </>
        )}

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
                  `${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001"}/api/analyse/${video.id}`,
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

        {/* Left: preview (EDL-synced player for B, phone preview for A — larger for A) */}
        {showPreview && (
          <div style={{ width: pipelineType === "A" ? 400 : 240, borderRight: "1px solid var(--border-subtle)", flexShrink: 0 }}>
            {useEdl
              ? <PreviewPlayer video={video} />
              : <PhonePreview video={video} onTimeUpdate={setCurrentTime} seekTo={seekTo}
                  size={pipelineType === "A" ? { w: 320, h: 569 } : undefined} />}
          </div>
        )}

        {/* Center: Transcript + timeline */}
        <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>
          <div style={{ flex: 1, overflowY: "auto", padding: "16px" }}>
            {segments.length === 0 ? (
              pipelineType === "A" ? (
                <StoryboardFilmstrip video={video} />
              ) : (
                <div style={{ color: "var(--text-muted)", fontSize: 13, lineHeight: 1.7 }}>
                  No segments yet. The upload step will transcribe and analyse your video automatically.
                </div>
              )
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

          {/* Timeline — editable EDL (Pipeline B) or legacy SVG analysis view (A) */}
          {useEdl ? (
            <div style={{ flexShrink: 0 }}>
              {edl
                ? <Timeline />
                : <div style={{ padding: 16, fontSize: 12, color: "var(--text-muted)" }}>Building timeline…</div>}
            </div>
          ) : (!!video.source_file_path || segments.length > 0) && (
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

        {/* Right: suggestion panel (when a marker is selected) or tabbed panel */}
        <div style={{ width: 288, borderLeft: "1px solid var(--border-subtle)", flexShrink: 0, display: "flex", flexDirection: "column" }}>
          {useEdl && selectedSuggestionId ? (
            <SuggestionPanel video={video} />
          ) : useEdl && selectedOverlayId ? (
            <OverlayInspector />
          ) : useEdl && selectedItemId ? (
            <ClipInspector />
          ) : (
          <>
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
            {rightPanel === "clip" && (
              <ClipStoryboardPanel videoId={video.id} />
            )}
            {rightPanel === "cleanup" && (
              <CleanupPanel videoId={video.id} />
            )}
            {rightPanel === "voice" && (
              <VoicePanel videoId={video.id} transcript={fullText} />
            )}
            {rightPanel === "log" && (
              <ProcessingLog videoId={video.id} />
            )}
          </div>
          </>
          )}
        </div>
      </div>
    </div>
  );
}

function EngagementDot({ score }: { score: number }) {
  const color = score > 0.75 ? "var(--accent-teal)" : score > 0.5 ? "var(--accent-amber)" : "var(--destructive)";
  return <div style={{ width: 6, height: 6, borderRadius: "50%", background: color }} />;
}

// Pipeline A has no transcript segments — show the generated storyboard frames
// here instead of an empty "no segments" message.
function StoryboardFilmstrip({ video }: { video: ProjectVideo }) {
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
  const rs = video.render_spec;
  const images = rs?.storyboard_images ?? [];
  type Beat = { beat?: string; text?: string; visual?: string };
  const beats: Beat[] = ((rs?.script as { storyboard?: Beat[] } | undefined)?.storyboard) ?? [];

  if (images.length === 0 && beats.length === 0) {
    return (
      <div style={{ color: "var(--text-muted)", fontSize: 13, lineHeight: 1.7 }}>
        No storyboard yet. Use the <strong>Script</strong> panel to generate a script and frames —
        they&apos;ll appear here.
      </div>
    );
  }

  return (
    <div>
      <div style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em", color: "var(--text-muted)", marginBottom: 12 }}>
        Storyboard · {beats.length || images.length} shots
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 14 }}>
        {(beats.length ? beats : (images.map(() => ({})) as Beat[])).map((beat, i) => {
          const img = images[i];
          return (
            <div key={i} style={{ background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 10, overflow: "hidden" }}>
              <div style={{ aspectRatio: "9/16", background: "var(--elevated)", position: "relative" }}>
                {img ? (
                  <img src={img.startsWith("/") ? `${base}${img}` : img} alt={beat.visual ?? `Shot ${i + 1}`}
                    style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                ) : (
                  <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, color: "var(--text-muted)" }}>
                    no frame
                  </div>
                )}
                {beat.beat && (
                  <span style={{ position: "absolute", top: 6, left: 6, fontSize: 9, fontWeight: 700, textTransform: "uppercase", color: "#fff", background: "rgba(123,92,240,0.85)", borderRadius: 4, padding: "2px 6px" }}>
                    {beat.beat}
                  </span>
                )}
              </div>
              {beat.text && (
                <div style={{ padding: "7px 9px", fontSize: 11, color: "var(--text-body)", lineHeight: 1.4, display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                  {beat.text}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
}
