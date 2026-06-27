"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTheme } from "./ThemeProvider";
import {
  HomeIcon,
  FolderIcon,
  FilmIcon,
  BarChartIcon,
  CalendarIcon,
  SettingsIcon,
  MoonIcon,
  SunIcon,
} from "./icons";

const NAV = [
  { href: "/dashboard", label: "Home", Icon: HomeIcon },
  { href: "/projects", label: "Projects", Icon: FolderIcon },
  { href: "/calendar", label: "Calendar", Icon: CalendarIcon },
  { href: "/library", label: "Library", Icon: FilmIcon },
  { href: "/analytics", label: "Analytics", Icon: BarChartIcon },
  { href: "/settings", label: "Settings", Icon: SettingsIcon },
];

export function Sidebar() {
  const pathname = usePathname();
  const { theme, toggle } = useTheme();

  return (
    <aside
      className="fixed top-0 left-0 h-full flex flex-col z-40"
      style={{
        width: 220,
        backgroundColor: "var(--bg-base)",
        borderRight: "1px solid var(--border-subtle)",
      }}
    >
      {/* Wordmark */}
      <div
        className="flex items-center gap-2 px-3 shrink-0"
        style={{ height: 48, borderBottom: "1px solid var(--border-subtle)", overflow: "visible" }}
      >
        <img src="/cue-logo-trimmed.png" alt="Cue" style={{ height: 18, width: "auto", flexShrink: 0 }} />
        <span
          className="select-none"
          style={{ fontSize: 15, fontWeight: 600, letterSpacing: "-0.02em", color: "var(--text-primary)", lineHeight: 1 }}
        >
          Cue
        </span>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-2 py-2 overflow-y-auto">
        {NAV.map(({ href, label, Icon }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          return (
            <NavItem key={href} href={href} label={label} Icon={Icon} active={active} />
          );
        })}
      </nav>

      {/* Bottom */}
      <div
        className="shrink-0 px-3 py-3"
        style={{ borderTop: "1px solid var(--border-subtle)" }}
      >
        <div style={{ fontSize: 10, fontWeight: 600, color: "var(--text-muted)", letterSpacing: "0.04em", textTransform: "uppercase", marginBottom: 6 }}>
          Cue Studio
        </div>
        <div className="flex items-center justify-between">
          <span style={{ fontSize: 11, fontFamily: "var(--font-ibm-mono)", color: "var(--text-muted)" }}>
            v0.1.0
          </span>
          <button
            onClick={toggle}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="flex items-center justify-center transition-colors"
            style={{
              width: 24,
              height: 24,
              borderRadius: 6,
              background: "transparent",
              border: "1px solid var(--border-subtle)",
              color: "var(--text-muted)",
              cursor: "pointer",
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.backgroundColor = "var(--elevated)";
              e.currentTarget.style.color = "var(--text-primary)";
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = "transparent";
              e.currentTarget.style.color = "var(--text-muted)";
            }}
          >
            {theme === "dark" ? <SunIcon size={12} /> : <MoonIcon size={12} />}
          </button>
        </div>
      </div>
    </aside>
  );
}

function NavItem({
  href,
  label,
  Icon,
  active,
}: {
  href: string;
  label: string;
  Icon: React.ComponentType<{ size?: number }>;
  active: boolean;
}) {
  return (
    <Link
      href={href}
      className="flex items-center gap-2 relative transition-colors"
      style={{
        height: 32,
        padding: "0 8px",
        borderRadius: 6,
        fontSize: 13,
        fontWeight: active ? 500 : 400,
        color: active ? "var(--text-primary)" : "var(--text-muted)",
        backgroundColor: active ? "var(--elevated)" : "transparent",
        textDecoration: "none",
        marginBottom: 1,
      }}
      onMouseEnter={(e) => {
        if (!active) {
          e.currentTarget.style.backgroundColor = "var(--elevated)";
          e.currentTarget.style.color = "var(--text-primary)";
        }
      }}
      onMouseLeave={(e) => {
        if (!active) {
          e.currentTarget.style.backgroundColor = "transparent";
          e.currentTarget.style.color = "var(--text-muted)";
        }
      }}
    >
      {active && (
        <span style={{
          position: "absolute", left: 0, top: 6, bottom: 6,
          width: 2, borderRadius: "0 2px 2px 0", backgroundColor: "var(--accent-blue)",
        }} />
      )}
      <Icon size={14} />
      {label}
    </Link>
  );
}
