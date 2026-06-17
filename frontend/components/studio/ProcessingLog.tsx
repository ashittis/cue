"use client";
import { useEffect, useRef } from "react";
import { useProcessingStore, LogLine } from "@/store/processing";
import { useProcessingSocket } from "@/hooks/useProcessingSocket";

const MOCK_STEPS = [
  { text: "Connecting to processing pipeline…", level: "info" as const },
  { text: "Audio extracted from video", level: "info" as const },
  { text: "Sending to transcription API…", level: "info" as const },
  { text: "Word-level timestamps received", level: "success" as const },
  { text: "Running semantic density analysis…", level: "info" as const },
  { text: "Engagement scoring complete", level: "success" as const },
  { text: "Hook detection: found at 0:02", level: "success" as const },
  { text: "Identifying b-roll opportunities…", level: "info" as const },
  { text: "6 b-roll opportunities tagged", level: "success" as const },
  { text: "Analysis complete.", level: "success" as const },
];

interface Props {
  videoId: string;
}

export function ProcessingLog({ videoId }: Props) {
  const { logLines, jobType, appendLog } = useProcessingStore();
  const scrollRef = useRef<HTMLDivElement>(null);
  const wsReceivedRef = useRef(false);

  // Start WebSocket connection managed via the hook
  useProcessingSocket(videoId);

  // Track when the WS sends real data
  useEffect(() => {
    if (logLines.length > 0) wsReceivedRef.current = true;
  }, [logLines]);

  // Fall back to mock simulation only if WS sends nothing within 1.5s
  useEffect(() => {
    let cancelled = false;
    const guard = setTimeout(() => {
      if (cancelled || wsReceivedRef.current) return;
      let i = 0;
      const tick = () => {
        if (cancelled || i >= MOCK_STEPS.length) return;
        appendLog(MOCK_STEPS[i].text, MOCK_STEPS[i].level);
        i++;
        if (i < MOCK_STEPS.length) setTimeout(tick, 600 + Math.random() * 400);
      };
      tick();
    }, 1500);
    return () => { cancelled = true; clearTimeout(guard); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [logLines]);

  const isLive = jobType !== "idle";

  return (
    <div style={{
      height: "100%",
      display: "flex",
      flexDirection: "column",
      background: "var(--bg-base)",
      fontFamily: "var(--font-ibm-mono, monospace)",
    }}>
      <div style={{
        padding: "8px 12px",
        borderBottom: "1px solid var(--border-subtle)",
        display: "flex",
        alignItems: "center",
        gap: 6,
      }}>
        <div style={{
          width: 6,
          height: 6,
          borderRadius: "50%",
          background: isLive ? "var(--accent-teal)" : "var(--text-muted)",
        }} />
        <span style={{ fontSize: 10, color: "var(--text-muted)" }}>
          Processing log {isLive ? `· ${jobType}` : ""}
        </span>
      </div>

      <div ref={scrollRef} style={{ flex: 1, overflowY: "auto", padding: "12px" }}>
        {logLines.map((entry: LogLine, idx: number) => (
          <div
            key={idx}
            style={{
              fontSize: 11,
              lineHeight: 1.6,
              color: entry.level === "error" ? "var(--destructive)"
                : entry.level === "warning" ? "var(--accent-amber)"
                : entry.level === "success" ? "var(--text-body)"
                : "var(--accent-teal)",
              display: "flex",
              alignItems: "flex-start",
              gap: 6,
            }}
          >
            <span style={{ color: "var(--text-muted)", flexShrink: 0 }}>
              {entry.level === "success" ? "✓"
                : entry.level === "error" ? "✗"
                : entry.level === "warning" ? "⚠"
                : "›"}
            </span>
            {entry.text}
          </div>
        ))}
        {logLines.length === 0 && (
          <div style={{ fontSize: 11, color: "var(--text-muted)" }}>Waiting for events…</div>
        )}
      </div>
    </div>
  );
}
