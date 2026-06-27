"use client";
import { useRef, useEffect, useState } from "react";
import { ProjectVideo } from "@/types/project";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

interface Props {
  video: ProjectVideo;
  onTimeUpdate?: (t: number) => void;
  seekTo?: number;
  size?: { w: number; h: number };
}

export function PhonePreview({ video, onTimeUpdate, seekTo, size }: Props) {
  const { w: phoneW, h: phoneH } = size ?? { w: 200, h: 356 };
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (videoRef.current && seekTo !== undefined) {
      videoRef.current.currentTime = seekTo;
    }
  }, [seekTo]);

  const src = video.preview_url
    ? (video.preview_url.startsWith("/") ? `${BASE}${video.preview_url}` : video.preview_url)
    : video.source_file_path
    ? (video.source_file_path.startsWith("/") ? `${BASE}${video.source_file_path}` : video.source_file_path)
    : null;

  return (
    <div style={{
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      height: "100%",
      padding: "16px",
    }}>
      {/* Phone frame */}
      <div style={{
        width: phoneW,
        height: phoneH,
        background: "#1a1a1a",
        borderRadius: 24,
        border: "3px solid var(--border-strong)",
        overflow: "hidden",
        position: "relative",
        boxShadow: "0 16px 48px rgba(0,0,0,0.5)",
      }}>
        {/* Notch */}
        <div style={{
          position: "absolute",
          top: 0,
          left: "50%",
          transform: "translateX(-50%)",
          width: 64,
          height: 16,
          background: "#1a1a1a",
          borderBottomLeftRadius: 8,
          borderBottomRightRadius: 8,
          zIndex: 2,
        }} />

        {src ? (
          <video
            ref={videoRef}
            src={src}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
            onTimeUpdate={() => {
              if (videoRef.current) onTimeUpdate?.(videoRef.current.currentTime);
            }}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            playsInline
          />
        ) : (
          <div style={{
            width: "100%",
            height: "100%",
            background: "var(--bg-base)",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: 8,
          }}>
            <div style={{ fontSize: 28 }}>📹</div>
            <span style={{ fontSize: 11, color: "var(--text-muted)", textAlign: "center", padding: "0 16px" }}>
              Upload video to preview
            </span>
          </div>
        )}

        {/* Platform overlay — TikTok style */}
        {src && (
          <div style={{
            position: "absolute",
            bottom: 0,
            left: 0,
            right: 0,
            background: "linear-gradient(transparent, rgba(0,0,0,0.7))",
            padding: "32px 10px 12px",
          }}>
            <div style={{ fontSize: 9, fontWeight: 600, color: "rgba(255,255,255,0.9)" }}>
              @brand_name
            </div>
            <div style={{ fontSize: 8, color: "rgba(255,255,255,0.7)", marginTop: 2 }}>
              ♬ Original audio
            </div>
          </div>
        )}
      </div>

      {/* Controls */}
      {src && (
        <div style={{ display: "flex", gap: 12, marginTop: 12 }}>
          <button
            onClick={() => {
              if (!videoRef.current) return;
              playing ? videoRef.current.pause() : videoRef.current.play();
            }}
            style={{
              background: "var(--elevated)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 6,
              padding: "6px 16px",
              fontSize: 12,
              color: "var(--text-body)",
              cursor: "pointer",
            }}
          >
            {playing ? "⏸" : "▶"}
          </button>
        </div>
      )}
    </div>
  );
}
