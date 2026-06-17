"use client";
import { useEffect, useRef, useState } from "react";
import { Segment } from "@/types/project";
import { useTimelineStore } from "@/store/timeline";

interface Props {
  videoId: string;
  segments: Segment[];
  currentTime: number;
  duration: number;
  onSeek: (t: number) => void;
  selectedSegmentId: number | null;
  onSelectSegment: (id: number) => void;
  showFillers: boolean;
  showBroll: boolean;
  zoom: number;
}

interface Tooltip {
  x: number;
  y: number;
  text: string;
  segType: string;
  timeRange: string;
}

const LABEL_WIDTH = 88;
const RULER_H = 28;
const SEG_H = 52;
const ENG_H = 36;
const BROLL_H = 36;

const SEGMENT_COLORS: Record<string, string> = {
  hook: "var(--accent-violet)",
  cta: "var(--accent-teal)",
  conflict: "var(--accent-amber)",
  reveal: "var(--accent-blue)",
  filler: "var(--text-muted)",
  transition: "#444",
};

function getRulerStep(dur: number): { minor: number; major: number } {
  if (dur <= 30) return { minor: 1, major: 5 };
  if (dur <= 90) return { minor: 2, major: 10 };
  if (dur <= 300) return { minor: 5, major: 30 };
  return { minor: 10, major: 60 };
}

function formatTime(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return m > 0 ? `${m}:${sec.toString().padStart(2, "0")}` : `${sec}s`;
}

export function WaveformTimeline({
  segments,
  currentTime,
  duration,
  onSeek,
  selectedSegmentId,
  onSelectSegment,
  showFillers,
  showBroll,
  zoom,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState(800);
  const [tooltip, setTooltip] = useState<Tooltip | null>(null);
  const isDragging = useRef(false);
  const zoomRef = useRef(zoom);
  const { setZoom } = useTimelineStore();

  useEffect(() => { zoomRef.current = zoom; }, [zoom]);

  useEffect(() => {
    if (!containerRef.current) return;
    const ro = new ResizeObserver((entries) => {
      setContainerWidth(entries[0].contentRect.width);
    });
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  // Ctrl+scroll to zoom — needs non-passive listener
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.25 : -0.25;
      setZoom(zoomRef.current + delta);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [setZoom]);

  const dur = Math.max(duration, 1);
  const trackWidth = Math.max((containerWidth - LABEL_WIDTH) * zoom, 1);
  const px = (t: number) => (t / dur) * trackWidth;
  const t2px = (t: number) => LABEL_WIDTH + px(t);

  const tracks = [
    { key: "segments", label: "Segments", color: "var(--accent-blue)", height: SEG_H },
    { key: "engagement", label: "Engagement", color: "var(--accent-amber)", height: ENG_H },
    ...(showBroll ? [{ key: "broll", label: "B-roll", color: "var(--accent-teal)", height: BROLL_H }] : []),
  ];

  const trackOffsets: Record<string, number> = {};
  let yOffset = RULER_H;
  for (const t of tracks) {
    trackOffsets[t.key] = yOffset;
    yOffset += t.height;
  }
  const totalHeight = yOffset + 4;

  function seekFromEvent(e: React.MouseEvent<SVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left - LABEL_WIDTH;
    return Math.max(0, Math.min(dur, (x / trackWidth) * dur));
  }

  function handleClick(e: React.MouseEvent<SVGElement>) {
    onSeek(seekFromEvent(e));
  }

  function handleMouseMove(e: React.MouseEvent<SVGElement>) {
    if (!isDragging.current) return;
    onSeek(seekFromEvent(e));
  }

  function handleMouseUp() {
    isDragging.current = false;
  }

  function showTooltip(e: React.MouseEvent, seg: Segment) {
    const containerRect = containerRef.current?.getBoundingClientRect();
    if (!containerRect) return;
    setTooltip({
      x: e.clientX - containerRect.left,
      y: e.clientY - containerRect.top,
      text: seg.text.slice(0, 140) + (seg.text.length > 140 ? "…" : ""),
      segType: seg.segment_type ?? "",
      timeRange: `${formatTime(seg.start)} → ${formatTime(seg.end)}`,
    });
  }

  const { minor, major } = getRulerStep(dur);
  const ticks: number[] = [];
  for (let t = 0; t <= dur; t += minor) ticks.push(Math.round(t * 10) / 10);

  const visibleSegments = segments.filter((seg) =>
    showFillers ? true : seg.segment_type !== "filler"
  );

  const svgWidth = LABEL_WIDTH + trackWidth;

  return (
    <div
      ref={containerRef}
      style={{
        background: "var(--surface)",
        borderTop: "1px solid var(--border-subtle)",
        userSelect: "none",
        overflowX: zoom > 1 ? "auto" : "hidden",
        position: "relative",
      }}
    >
      <svg
        width={svgWidth}
        height={totalHeight}
        style={{ display: "block", cursor: isDragging.current ? "ew-resize" : "crosshair" }}
        onClick={handleClick}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={() => {
          isDragging.current = false;
          setTooltip(null);
        }}
      >
        {/* Label sidebar background */}
        <rect x={0} y={0} width={LABEL_WIDTH} height={totalHeight} fill="var(--elevated)" />
        {/* Track area background */}
        <rect x={LABEL_WIDTH} y={0} width={trackWidth} height={totalHeight} fill="var(--bg-base)" />

        {/* Ruler background */}
        <rect x={LABEL_WIDTH} y={0} width={trackWidth} height={RULER_H} fill="var(--elevated)" />
        <line x1={0} y1={RULER_H} x2={svgWidth} y2={RULER_H} stroke="var(--border-subtle)" strokeWidth={1} />

        {/* Ruler ticks */}
        {ticks.map((s) => {
          const isMajor = s % major === 0;
          return (
            <g key={s}>
              <line
                x1={t2px(s)} y1={isMajor ? RULER_H - 10 : RULER_H - 4}
                x2={t2px(s)} y2={RULER_H}
                stroke={isMajor ? "var(--border-strong)" : "var(--border-subtle)"}
                strokeWidth={1}
              />
              {isMajor && (
                <text x={t2px(s) + 3} y={RULER_H - 13} fontSize={9} fill="var(--text-muted)">
                  {formatTime(s)}
                </text>
              )}
            </g>
          );
        })}

        {/* Label sidebar divider */}
        <line x1={LABEL_WIDTH} y1={0} x2={LABEL_WIDTH} y2={totalHeight} stroke="var(--border-subtle)" strokeWidth={1} />

        {/* Track rows */}
        {tracks.map((track) => {
          const trackY = trackOffsets[track.key];
          return (
            <g key={track.key}>
              <circle cx={10} cy={trackY + track.height / 2} r={3} fill={track.color} fillOpacity={0.8} />
              <text x={20} y={trackY + track.height / 2 + 3} fontSize={8.5} fill="var(--text-muted)">
                {track.label.toUpperCase()}
              </text>
              <line
                x1={0} y1={trackY + track.height}
                x2={svgWidth} y2={trackY + track.height}
                stroke="var(--border-subtle)" strokeWidth={0.5}
              />
            </g>
          );
        })}

        {/* Segments track */}
        {visibleSegments.map((seg) => {
          const x = t2px(seg.start);
          const w = Math.max(2, px(seg.end - seg.start));
          const color = SEGMENT_COLORS[seg.segment_type ?? ""] ?? "var(--accent-blue)";
          const selected = seg.id === selectedSegmentId;
          const trackY = trackOffsets.segments;
          return (
            <g
              key={seg.id}
              onClick={(e) => { e.stopPropagation(); onSelectSegment(seg.id); }}
              onMouseEnter={(e) => showTooltip(e, seg)}
              onMouseLeave={() => setTooltip(null)}
              style={{ cursor: "pointer" }}
            >
              <rect
                x={x} y={trackY + 4}
                width={w} height={SEG_H - 8}
                rx={3}
                fill={color}
                fillOpacity={selected ? 0.9 : 0.5}
                stroke={selected ? color : "none"}
                strokeWidth={1.5}
              />
              {w > 36 && seg.segment_type && (
                <text x={x + 6} y={trackY + SEG_H / 2 + 3} fontSize={9} fill="#fff" fontWeight={700}>
                  {seg.segment_type.toUpperCase()}
                </text>
              )}
            </g>
          );
        })}

        {/* Engagement track */}
        {segments.map((seg) => {
          const x = t2px(seg.start);
          const w = Math.max(2, px(seg.end - seg.start));
          const score = seg.engagement_score ?? 0.5;
          const trackY = trackOffsets.engagement;
          const barH = (ENG_H - 8) * score;
          return (
            <rect
              key={seg.id}
              x={x + 1} y={trackY + ENG_H - 4 - barH}
              width={Math.max(1, w - 2)} height={barH}
              rx={2}
              fill={score > 0.75 ? "var(--accent-teal)" : score > 0.5 ? "var(--accent-amber)" : "var(--destructive)"}
              fillOpacity={0.75}
            />
          );
        })}

        {/* B-roll track */}
        {showBroll && trackOffsets.broll !== undefined &&
          segments.flatMap((seg) =>
            (seg.broll_opportunities ?? []).map((opp, oi) => {
              const x = t2px(opp.timestamp_start);
              const w = Math.max(4, px(opp.timestamp_end - opp.timestamp_start));
              const trackY = trackOffsets.broll;
              return (
                <rect
                  key={`${seg.id}-${oi}`}
                  x={x} y={trackY + 4}
                  width={w} height={BROLL_H - 8}
                  rx={3}
                  fill={opp.status === "ready" ? "var(--accent-teal)" : "var(--accent-violet)"}
                  fillOpacity={0.6}
                />
              );
            })
          )
        }

        {/* Playhead line */}
        <line
          x1={t2px(currentTime)} y1={12}
          x2={t2px(currentTime)} y2={totalHeight}
          stroke="var(--accent-blue)" strokeWidth={1.5}
          style={{ pointerEvents: "none" }}
        />
        {/* Playhead draggable head */}
        <rect
          x={t2px(currentTime) - 5} y={0}
          width={10} height={12}
          rx={2}
          fill="var(--accent-blue)"
          style={{ cursor: "ew-resize" }}
          onMouseDown={(e) => {
            e.stopPropagation();
            isDragging.current = true;
          }}
        />
      </svg>

      {/* Hover tooltip */}
      {tooltip && (
        <div
          style={{
            position: "absolute",
            left: Math.min(tooltip.x + 10, containerWidth - 240),
            top: tooltip.y - 8,
            transform: "translateY(-100%)",
            background: "var(--elevated)",
            border: "1px solid var(--border-strong)",
            borderRadius: 6,
            padding: "8px 10px",
            fontSize: 11,
            color: "var(--text-body)",
            maxWidth: 230,
            pointerEvents: "none",
            zIndex: 10,
            boxShadow: "0 4px 16px rgba(0,0,0,0.4)",
            lineHeight: 1.5,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 5 }}>
            {tooltip.segType && (
              <span style={{ fontSize: 9, fontWeight: 700, color: "var(--accent-blue)", textTransform: "uppercase", letterSpacing: "0.05em" }}>
                {tooltip.segType}
              </span>
            )}
            <span style={{ fontSize: 9, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>
              {tooltip.timeRange}
            </span>
          </div>
          {tooltip.text}
        </div>
      )}
    </div>
  );
}
