"use client";
/**
 * Right-side inspector for the selected EDL clip — per-clip edit controls that the
 * timeline gestures don't cover: speed, audio volume + fades, colour grade, and a
 * Ken Burns punch-in. Every change is one store.commit (→ one undo / autosave /
 * proxy re-render), mirroring the rest of the editor.
 *
 * Sections are added per roadmap phase: Phase 2 (speed/volume/fades),
 * Phase 3 (colour), Phase 7 (Ken Burns).
 */
import { useEdlStore } from "@/store/edl";
import {
  itemById, setItemSpeed, setItemVolume, setItemFade, setItemColor, setItemKenBurns,
} from "@/lib/edl/ops";
import type { EDLItem } from "@/types/project";

const COLOR_PRESETS = ["none", "warm", "cool", "mono", "punch"];

export function ClipInspector() {
  const { edl, selectedItemId, commit, selectItem } = useEdlStore();
  const item = edl && selectedItemId ? itemById(edl, selectedItemId) : undefined;
  if (!item) return null;

  const isAudio = item.kind === "audio" || item.link_state === "linked"; // linked pair carries audio
  const speed = item.speed || 1;
  const volume = item.volume ?? 1;
  const fadeIn = item.fade_in ?? 0;
  const fadeOut = item.fade_out ?? 0;
  const color = item.color ?? {};
  const kb = item.ken_burns ?? null;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflowY: "auto" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", borderBottom: "1px solid var(--border-subtle)" }}>
        <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: "var(--text-primary)" }}>
          {item.origin === "insert" ? "◳ Insert" : item.label || "Clip"}
        </span>
        <span style={{ fontSize: 10, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>
          {item.timeline_start.toFixed(2)}→{item.timeline_end.toFixed(2)}s
        </span>
        <div style={{ flex: 1 }} />
        <button onClick={() => selectItem(null)} title="Close"
          style={{ fontSize: 12, border: "none", background: "none", color: "var(--text-muted)", cursor: "pointer" }}>✕</button>
      </div>

      <div style={{ padding: "8px 12px", display: "flex", flexDirection: "column", gap: 14 }}>
        {/* ── Speed ── */}
        <Section title="Speed">
          <Slider min={0.25} max={4} step={0.05} value={speed}
            onChange={(v) => commit((c) => setItemSpeed(c, item.id, v))} fmt={(v) => `${v.toFixed(2)}×`} />
          <Presets values={[0.5, 1, 1.5, 2]} cur={speed} fmt={(v) => `${v}×`}
            onPick={(v) => commit((c) => setItemSpeed(c, item.id, v))} />
        </Section>

        {/* ── Audio ── */}
        <Section title="Audio" hint={isAudio ? undefined : "video-only clip"}>
          <Row label="Volume">
            <Slider min={0} max={2} step={0.05} value={volume}
              onChange={(v) => commit((c) => setItemVolume(c, item.id, v))} fmt={(v) => `${Math.round(v * 100)}%`} />
          </Row>
          <Row label="Fade in">
            <Slider min={0} max={3} step={0.1} value={fadeIn}
              onChange={(v) => commit((c) => setItemFade(c, item.id, v, null))} fmt={(v) => `${v.toFixed(1)}s`} />
          </Row>
          <Row label="Fade out">
            <Slider min={0} max={3} step={0.1} value={fadeOut}
              onChange={(v) => commit((c) => setItemFade(c, item.id, null, v))} fmt={(v) => `${v.toFixed(1)}s`} />
          </Row>
        </Section>

        {/* ── Colour (Phase 3) ── */}
        <Section title="Colour">
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginBottom: 6 }}>
            {COLOR_PRESETS.map((p) => {
              const active = (color.preset ?? "none") === p;
              return (
                <button key={p} onClick={() => commit((c) => setItemColor(c, item.id, { preset: p === "none" ? null : p }))}
                  style={{ fontSize: 10, padding: "2px 8px", borderRadius: 4, cursor: "pointer", textTransform: "capitalize",
                    border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                    background: active ? "var(--accent-blue)" : "transparent", color: active ? "#fff" : "var(--text-body)" }}>
                  {p}
                </button>
              );
            })}
          </div>
          <Row label="Brightness">
            <Slider min={-0.5} max={0.5} step={0.02} value={color.brightness ?? 0}
              onChange={(v) => commit((c) => setItemColor(c, item.id, { brightness: v }))} fmt={(v) => v.toFixed(2)} />
          </Row>
          <Row label="Contrast">
            <Slider min={0.5} max={2} step={0.05} value={color.contrast ?? 1}
              onChange={(v) => commit((c) => setItemColor(c, item.id, { contrast: v }))} fmt={(v) => v.toFixed(2)} />
          </Row>
          <Row label="Saturation">
            <Slider min={0} max={2.5} step={0.05} value={color.saturation ?? 1}
              onChange={(v) => commit((c) => setItemColor(c, item.id, { saturation: v }))} fmt={(v) => v.toFixed(2)} />
          </Row>
        </Section>

        {/* ── Ken Burns punch-in (Phase 7) ── */}
        <Section title="Punch-in">
          <div style={{ display: "flex", gap: 4, marginBottom: 6 }}>
            <button onClick={() => commit((c) => setItemKenBurns(c, item.id, kb ? null : { from_scale: 1.0, to_scale: 1.12, focus_x: 0.5, focus_y: 0.5 }))}
              style={{ fontSize: 10, padding: "3px 10px", borderRadius: 4, cursor: "pointer",
                border: `1px solid ${kb ? "var(--accent-violet)" : "var(--border-subtle)"}`,
                background: kb ? "var(--accent-violet)" : "transparent", color: kb ? "#fff" : "var(--text-body)" }}>
              {kb ? "Punch-in on" : "Add punch-in"}
            </button>
          </div>
          {kb && (
            <Row label="Zoom to">
              <Slider min={1.02} max={1.4} step={0.02} value={kb.to_scale}
                onChange={(v) => commit((c) => setItemKenBurns(c, item.id, { ...kb, to_scale: v }))} fmt={(v) => `${v.toFixed(2)}×`} />
            </Row>
          )}
        </Section>
      </div>
    </div>
  );
}

function Section({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 6, marginBottom: 6 }}>
        <span style={{ fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em", color: "var(--text-muted)" }}>{title}</span>
        {hint && <span style={{ fontSize: 9, color: "var(--text-disabled, #666)" }}>{hint}</span>}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>{children}</div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <span style={{ fontSize: 10, color: "var(--text-muted)", width: 64, flexShrink: 0 }}>{label}</span>
      <div style={{ flex: 1 }}>{children}</div>
    </div>
  );
}

function Slider({ min, max, step, value, onChange, fmt }: {
  min: number; max: number; step: number; value: number; onChange: (v: number) => void; fmt: (v: number) => string;
}) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))} style={{ flex: 1 }} />
      <span style={{ fontSize: 9.5, color: "var(--accent-blue)", fontFamily: "var(--font-ibm-mono, monospace)", minWidth: 34, textAlign: "right" }}>
        {fmt(value)}
      </span>
    </div>
  );
}

function Presets<T extends number>({ values, cur, fmt, onPick }: {
  values: T[]; cur: number; fmt: (v: T) => string; onPick: (v: T) => void;
}) {
  return (
    <div style={{ display: "flex", gap: 4, marginTop: 4 }}>
      {values.map((v) => {
        const active = Math.abs(cur - v) < 1e-6;
        return (
          <button key={v} onClick={() => onPick(v)}
            style={{ fontSize: 10, padding: "2px 8px", borderRadius: 4, cursor: "pointer",
              border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-subtle)"}`,
              background: active ? "var(--accent-blue)" : "transparent", color: active ? "#fff" : "var(--text-body)" }}>
            {fmt(v)}
          </button>
        );
      })}
    </div>
  );
}
