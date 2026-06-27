"use client";

import { useTheme } from "@/components/layout/ThemeProvider";

interface HeroBannerProps {
  greeting: string;
  dateLabel: string;
  onNew: () => void;
}

/** Hero banner — solid surface that adapts to the active light/dark theme. */
export function HeroBanner({ greeting, dateLabel, onNew }: HeroBannerProps) {
  const { theme } = useTheme();
  const light = theme === "light";

  return (
    <div
      style={{
        position: "relative",
        overflow: "hidden",
        borderRadius: 14,
        minHeight: 150,
        padding: "30px 28px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        background: light ? "#e8efff" : "#0e1c40",
        border: light ? "1px solid rgba(99,140,255,0.28)" : "1px solid rgba(99,140,255,0.18)",
        boxShadow: light
          ? "0 10px 30px rgba(99,140,255,0.18), inset 0 1px 0 rgba(255,255,255,0.6)"
          : "0 10px 40px rgba(10,20,60,0.45), inset 0 1px 0 rgba(255,255,255,0.04)",
      }}
    >
      {/* Content */}
      <div style={{ position: "relative", zIndex: 1 }}>
        <p style={{ fontSize: 11, color: light ? "rgba(60,80,150,0.75)" : "rgba(200,212,255,0.7)", margin: "0 0 6px", fontWeight: 500, letterSpacing: "0.03em" }}>
          {dateLabel}
        </p>
        <h1 style={{ fontSize: 28, fontWeight: 700, color: light ? "#0a0e1a" : "#fff", margin: 0, letterSpacing: "-0.02em" }}>
          {greeting}, <span style={{ color: light ? "#4f7cff" : "#9db8ff" }}>Creator</span>
        </h1>
      </div>

      <button
        onClick={onNew}
        className="transition-opacity"
        style={{
          position: "relative", zIndex: 1, flexShrink: 0,
          height: 36, padding: "0 18px", borderRadius: 9,
          fontSize: 13, fontWeight: 600, color: light ? "#ffffff" : "#0a1020",
          background: light ? "#4f7cff" : "#aac4ff",
          border: "none", cursor: "pointer",
          boxShadow: light ? "0 4px 18px rgba(79,124,255,0.4)" : "0 4px 18px rgba(120,160,255,0.35)",
        }}
        onMouseEnter={(e) => { e.currentTarget.style.opacity = "0.9"; }}
        onMouseLeave={(e) => { e.currentTarget.style.opacity = "1"; }}
      >
        + New Project
      </button>
    </div>
  );
}
