"use client";
/**
 * Right-side inspector for the selected text overlay (Phase 4). Edits text, size,
 * colour, background box, on-screen position, and timing — each through one
 * store.commit so it joins the same undo/autosave/proxy cycle as every other edit.
 */
import { useEdlStore } from "@/store/edl";
import { updateOverlay, removeOverlay } from "@/lib/edl/ops";

export function OverlayInspector() {
  const { edl, selectedOverlayId, commit, selectOverlay } = useEdlStore();
  const ov = edl?.overlays?.find((o) => o.id === selectedOverlayId);
  if (!ov) return null;
  const set = (patch: Parameters<typeof updateOverlay>[2]) => commit((c) => updateOverlay(c, ov.id, patch));

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflowY: "auto" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 12px", borderBottom: "1px solid var(--border-subtle)" }}>
        <span style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", color: "var(--text-primary)" }}>Text overlay</span>
        <div style={{ flex: 1 }} />
        <button onClick={() => selectOverlay(null)} title="Close"
          style={{ fontSize: 12, border: "none", background: "none", color: "var(--text-muted)", cursor: "pointer" }}>✕</button>
      </div>

      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 12 }}>
        <textarea value={ov.text} onChange={(e) => set({ text: e.target.value })} rows={2}
          placeholder="Title text…"
          style={{ width: "100%", resize: "vertical", fontSize: 13, padding: "6px 8px", borderRadius: 5,
            background: "var(--bg-base)", color: "var(--text-primary)", border: "1px solid var(--border-subtle)" }} />

        <Field label="Size">
          <input type="range" min={24} max={140} step={2} value={ov.size}
            onChange={(e) => set({ size: parseInt(e.target.value) })} style={{ flex: 1 }} />
          <Num>{ov.size}px</Num>
        </Field>

        <Field label="Colour">
          <input type="color" value={ov.color} onChange={(e) => set({ color: e.target.value })}
            style={{ width: 36, height: 24, border: "none", background: "none", cursor: "pointer" }} />
          <label style={{ fontSize: 10, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 5, marginLeft: 8 }}>
            <input type="checkbox" checked={ov.bg} onChange={(e) => set({ bg: e.target.checked })} /> backdrop
          </label>
        </Field>

        <Field label="X">
          <input type="range" min={0} max={1} step={0.01} value={ov.x}
            onChange={(e) => set({ x: parseFloat(e.target.value) })} style={{ flex: 1 }} />
          <Num>{Math.round(ov.x * 100)}%</Num>
        </Field>
        <Field label="Y">
          <input type="range" min={0} max={1} step={0.01} value={ov.y}
            onChange={(e) => set({ y: parseFloat(e.target.value) })} style={{ flex: 1 }} />
          <Num>{Math.round(ov.y * 100)}%</Num>
        </Field>

        <Field label="Start">
          <input type="number" min={0} step={0.1} value={ov.timeline_start}
            onChange={(e) => set({ timeline_start: Math.max(0, parseFloat(e.target.value) || 0) })}
            style={numStyle} />
          <span style={{ fontSize: 10, color: "var(--text-muted)" }}>→</span>
          <input type="number" min={0} step={0.1} value={ov.timeline_end}
            onChange={(e) => set({ timeline_end: Math.max(ov.timeline_start + 0.2, parseFloat(e.target.value) || 0) })}
            style={numStyle} />
        </Field>

        <button onClick={() => { commit((c) => removeOverlay(c, ov.id)); selectOverlay(null); }}
          style={{ marginTop: 4, padding: "6px 10px", fontSize: 11, borderRadius: 5, cursor: "pointer",
            border: "1px solid var(--destructive)", background: "transparent", color: "var(--destructive)" }}>
          Delete overlay
        </button>
      </div>
    </div>
  );
}

const numStyle: React.CSSProperties = {
  width: 64, fontSize: 11, padding: "3px 6px", borderRadius: 4,
  background: "var(--bg-base)", color: "var(--text-body)", border: "1px solid var(--border-subtle)",
};

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <span style={{ fontSize: 10, color: "var(--text-muted)", width: 48, flexShrink: 0 }}>{label}</span>
      {children}
    </div>
  );
}

function Num({ children }: { children: React.ReactNode }) {
  return <span style={{ fontSize: 9.5, color: "var(--accent-blue)", fontFamily: "var(--font-ibm-mono, monospace)", minWidth: 34, textAlign: "right" }}>{children}</span>;
}
