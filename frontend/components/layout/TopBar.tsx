"use client";

import { SearchIcon, BellIcon, SunIcon, MoonIcon } from "./icons";
import { useTheme } from "./ThemeProvider";

export function TopBar() {
  const { theme, toggle } = useTheme();

  return (
    <header
      className="fixed top-0 right-0 flex items-center gap-1 px-5 z-30"
      style={{
        left: 220,
        height: 48,
        backgroundColor: "var(--bg-base)",
        borderBottom: "1px solid var(--border-subtle)",
      }}
    >
      {/* Search */}
      <div
        className="flex items-center gap-2 px-2 transition-colors"
        style={{
          width: 220,
          height: 28,
          borderRadius: 6,
          backgroundColor: "var(--surface)",
          border: "1px solid var(--border-subtle)",
          cursor: "text",
        }}
        onMouseEnter={(e) => { e.currentTarget.style.borderColor = "var(--border-strong)"; }}
        onMouseLeave={(e) => { e.currentTarget.style.borderColor = "var(--border-subtle)"; }}
      >
        <SearchIcon size={13} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
        <span style={{ fontSize: 12, color: "var(--text-muted)", flex: 1 }}>
          Search…
        </span>
        <span
          style={{
            fontSize: 10,
            fontFamily: "var(--font-ibm-mono)",
            color: "var(--text-muted)",
            padding: "1px 4px",
            borderRadius: 4,
            backgroundColor: "var(--elevated)",
            border: "1px solid var(--border-subtle)",
            lineHeight: "16px",
          }}
        >
          ⌘K
        </span>
      </div>

      <div className="flex-1" />

      {/* Create button */}
      <button
        className="flex items-center transition-colors"
        style={{
          height: 28,
          padding: "0 10px",
          borderRadius: 6,
          fontSize: 12,
          fontWeight: 500,
          color: "#fff",
          backgroundColor: "var(--accent-blue)",
          border: "none",
          cursor: "pointer",
          gap: 5,
        }}
        onMouseEnter={(e) => { e.currentTarget.style.opacity = "0.85"; }}
        onMouseLeave={(e) => { e.currentTarget.style.opacity = "1"; }}
      >
        + Create
      </button>

      {/* Theme toggle */}
      <button
        onClick={toggle}
        title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
        aria-label="Toggle theme"
        className="flex items-center justify-center transition-colors"
        style={{
          width: 28,
          height: 28,
          borderRadius: 6,
          color: "var(--text-muted)",
          backgroundColor: "transparent",
          border: "none",
          cursor: "pointer",
        }}
        onMouseEnter={(e) => { e.currentTarget.style.backgroundColor = "var(--elevated)"; e.currentTarget.style.color = "var(--text-primary)"; }}
        onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = "transparent"; e.currentTarget.style.color = "var(--text-muted)"; }}
      >
        {theme === "dark" ? <SunIcon size={14} /> : <MoonIcon size={14} />}
      </button>

      {/* Bell */}
      <button
        className="flex items-center justify-center transition-colors"
        style={{
          width: 28,
          height: 28,
          borderRadius: 6,
          color: "var(--text-muted)",
          backgroundColor: "transparent",
          border: "none",
        }}
        onMouseEnter={(e) => { e.currentTarget.style.backgroundColor = "var(--elevated)"; e.currentTarget.style.color = "var(--text-primary)"; }}
        onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = "transparent"; e.currentTarget.style.color = "var(--text-muted)"; }}
      >
        <BellIcon size={14} />
      </button>

      {/* Avatar — square like Cine Ledger */}
      <div
        className="flex items-center justify-center select-none"
        style={{
          width: 24,
          height: 24,
          borderRadius: 6,
          backgroundColor: "var(--text-primary)",
          color: "var(--bg-base)",
          fontSize: 10,
          fontWeight: 600,
          marginLeft: 4,
        }}
      >
        CU
      </div>
    </header>
  );
}
