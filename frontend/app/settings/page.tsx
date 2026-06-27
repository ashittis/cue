"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useTheme } from "@/components/layout/ThemeProvider";
import { InstagramIcon, SunIcon, MoonIcon } from "@/components/layout/icons";
import {
  listSocialAccounts,
  connectSocialAccount,
  disconnectSocialAccount,
  type SocialAccount,
} from "@/lib/api";
import type { SocialPlatform } from "@/types/project";

type PlatformMeta = {
  key: SocialPlatform;
  label: string;
  icon: React.ReactNode;
  rgb: string;
  placeholder: string;
};

const PLATFORMS: PlatformMeta[] = [
  { key: "instagram_reels", label: "Instagram", icon: <InstagramIcon size={18} />, rgb: "225,48,108", placeholder: "@yourhandle" },
  { key: "tiktok", label: "TikTok", icon: "🎵", rgb: "34,211,238", placeholder: "@yourhandle" },
  { key: "youtube_shorts", label: "YouTube", icon: "▶", rgb: "239,68,68", placeholder: "Channel name" },
  { key: "twitter", label: "X / Twitter", icon: "𝕏", rgb: "56,189,248", placeholder: "@yourhandle" },
];

export default function SettingsPage() {
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    try {
      setAccounts(await listSocialAccounts());
    } catch {
      setError("Could not load connected accounts (API offline).");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  const byPlatform = new Map(accounts.map((a) => [a.platform, a]));

  return (
    <AppShell>
      <div style={{ maxWidth: 760, padding: "8px 0" }}>
        {/* Header */}
        <div style={{ marginBottom: 24 }}>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: "0 0 4px" }}>
            Settings
          </h1>
          <p style={{ fontSize: 13, color: "var(--text-muted)", margin: 0 }}>
            Account and workspace settings.
          </p>
        </div>

        {/* Appearance */}
        <AppearanceSection />

        {/* Connected accounts */}
        <section>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 4 }}>
            <h2 style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", margin: 0 }}>
              Connected accounts
            </h2>
            <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
              {accounts.length} connected
            </span>
          </div>
          <p style={{ fontSize: 12, color: "var(--text-muted)", margin: "0 0 16px", lineHeight: 1.5 }}>
            Link the platforms you publish to. Scheduled posts only go live on platforms you&apos;ve
            connected here — the Calendar queues everything, and Cue posts it automatically once linked.
          </p>

          {error && (
            <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 12 }}>{error}</div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {PLATFORMS.map((p) => (
              <AccountRow
                key={p.key}
                meta={p}
                account={byPlatform.get(p.key) ?? null}
                disabled={loading}
                onChanged={load}
              />
            ))}
          </div>
        </section>
      </div>
    </AppShell>
  );
}

function AppearanceSection() {
  const { theme, toggle } = useTheme();

  const options: { value: "light" | "dark"; label: string; hint: string; icon: React.ReactNode }[] = [
    { value: "light", label: "Light", hint: "Bright surfaces, dark text", icon: <SunIcon size={16} /> },
    { value: "dark", label: "Dark", hint: "Dim surfaces, light text", icon: <MoonIcon size={16} /> },
  ];

  return (
    <section style={{ marginBottom: 32 }}>
      <h2 style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", margin: "0 0 4px" }}>
        Appearance
      </h2>
      <p style={{ fontSize: 12, color: "var(--text-muted)", margin: "0 0 16px", lineHeight: 1.5 }}>
        Choose how Cue looks. Your preference is saved to this browser.
      </p>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 12 }}>
        {options.map((opt) => {
          const active = theme === opt.value;
          return (
            <button
              key={opt.value}
              onClick={() => { if (!active) toggle(); }}
              style={{
                display: "flex", alignItems: "center", gap: 12, textAlign: "left",
                padding: "14px 16px", borderRadius: 10, cursor: "pointer",
                background: "var(--surface)",
                border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                boxShadow: active ? "0 0 0 1px var(--accent-blue), var(--card-shadow)" : "var(--card-shadow)",
                transition: "border-color 120ms, box-shadow 120ms",
              }}
            >
              <span style={{
                width: 36, height: 36, borderRadius: 9, flexShrink: 0,
                display: "flex", alignItems: "center", justifyContent: "center",
                background: active ? "rgba(79,124,255,0.14)" : "var(--elevated)",
                color: active ? "var(--accent-blue)" : "var(--text-muted)",
              }}>
                {opt.icon}
              </span>
              <span style={{ flex: 1, minWidth: 0 }}>
                <span style={{ display: "block", fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>
                  {opt.label}
                </span>
                <span style={{ display: "block", fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                  {opt.hint}
                </span>
              </span>
              <span style={{
                width: 16, height: 16, borderRadius: "50%", flexShrink: 0,
                border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-strong)"}`,
                display: "flex", alignItems: "center", justifyContent: "center",
              }}>
                {active && <span style={{ width: 8, height: 8, borderRadius: "50%", background: "var(--accent-blue)" }} />}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function AccountRow({
  meta,
  account,
  disabled,
  onChanged,
}: {
  meta: PlatformMeta;
  account: SocialAccount | null;
  disabled: boolean;
  onChanged: () => void;
}) {
  const [handle, setHandle] = useState("");
  const [busy, setBusy] = useState(false);
  const [rowError, setRowError] = useState("");
  const connected = !!account;

  async function connect() {
    const h = handle.trim().replace(/^@/, "");
    if (!h) { setRowError("Enter a handle"); return; }
    setBusy(true);
    setRowError("");
    try {
      await connectSocialAccount(meta.key, { handle: h });
      setHandle("");
      onChanged();
    } catch (e) {
      setRowError(e instanceof Error ? e.message : "Connect failed");
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true);
    setRowError("");
    try {
      await disconnectSocialAccount(meta.key);
      onChanged();
    } catch (e) {
      setRowError(e instanceof Error ? e.message : "Disconnect failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 14,
        padding: "14px 16px",
        borderRadius: 10,
        background: "var(--surface)",
        border: `1px solid ${connected ? `rgba(${meta.rgb},0.35)` : "var(--border-subtle)"}`,
        boxShadow: "var(--card-shadow)",
      }}
    >
      {/* Icon badge */}
      <div style={{
        width: 40, height: 40, borderRadius: 10, flexShrink: 0,
        display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18,
        background: `rgba(${meta.rgb},0.14)`, border: `1px solid rgba(${meta.rgb},0.3)`,
        color: `rgb(${meta.rgb})`,
      }}>
        {meta.icon}
      </div>

      {/* Label + status */}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>{meta.label}</div>
        {connected ? (
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, marginTop: 2 }}>
            <span style={{ width: 6, height: 6, borderRadius: "50%", background: "var(--accent-teal)", flexShrink: 0 }} />
            <span style={{ color: "var(--text-body)" }}>Connected as @{account!.handle}</span>
          </div>
        ) : (
          <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>Not connected</div>
        )}
        {rowError && <div style={{ fontSize: 11, color: "var(--destructive)", marginTop: 4 }}>{rowError}</div>}
      </div>

      {/* Action */}
      {connected ? (
        <button
          onClick={disconnect}
          disabled={busy || disabled}
          style={{
            flexShrink: 0, padding: "8px 14px", fontSize: 12, fontWeight: 600, borderRadius: 7,
            background: "none", border: "1px solid var(--border-subtle)", color: "var(--text-muted)",
            cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
          }}
        >
          {busy ? "…" : "Disconnect"}
        </button>
      ) : (
        <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
          <input
            value={handle}
            onChange={(e) => setHandle(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") connect(); }}
            placeholder={meta.placeholder}
            disabled={busy || disabled}
            style={{
              width: 150, padding: "8px 10px", fontSize: 12, borderRadius: 7,
              background: "var(--elevated)", border: "1px solid var(--border-subtle)",
              color: "var(--text-primary)",
            }}
          />
          <button
            onClick={connect}
            disabled={busy || disabled}
            style={{
              padding: "8px 16px", fontSize: 12, fontWeight: 600, borderRadius: 7,
              background: `rgb(${meta.rgb})`, border: "none", color: "#fff",
              cursor: busy ? "default" : "pointer", opacity: busy ? 0.6 : 1,
            }}
          >
            {busy ? "…" : "Connect"}
          </button>
        </div>
      )}
    </div>
  );
}
