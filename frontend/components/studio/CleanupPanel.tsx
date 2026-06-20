"use client";
/**
 * AI cleanup panel (Phases 5 & 6) — one-click silence and filler-word removal.
 * Both fetch transcript-derived ranges from the backend, then apply a single
 * deleteTimeRanges EDL transform (one undo / autosave / proxy step). Fillers show a
 * keep/drop checklist so the user can veto individual hits before cutting.
 */
import { useState } from "react";
import { useEdlStore } from "@/store/edl";
import { getSilences, getFillers, type FillerHit } from "@/lib/api";
import { deleteTimeRanges } from "@/lib/edl/ops";

export function CleanupPanel({ videoId }: { videoId: string }) {
  const { commit } = useEdlStore();
  const [busy, setBusy] = useState<"silence" | "filler" | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [fillers, setFillers] = useState<FillerHit[] | null>(null);
  const [drop, setDrop] = useState<Set<number>>(new Set());

  async function removeSilences() {
    setBusy("silence"); setMsg(null);
    try {
      const res = await getSilences(videoId);
      if (!res.count) { setMsg("No silences over the threshold found."); return; }
      commit((c) => deleteTimeRanges(c, res.ranges));
      setMsg(`Removed ${res.count} silences (−${res.removed_seconds}s).`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Failed");
    } finally { setBusy(null); }
  }

  async function scanFillers() {
    setBusy("filler"); setMsg(null); setFillers(null);
    try {
      const res = await getFillers(videoId);
      if (!res.count) { setMsg("No filler words found."); return; }
      setFillers(res.fillers);
      setDrop(new Set(res.fillers.map((_, i) => i))); // default: drop all
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Failed");
    } finally { setBusy(null); }
  }

  function applyFillers() {
    if (!fillers) return;
    const ranges = fillers.filter((_, i) => drop.has(i)).map((f) => [f.start, f.end] as [number, number]);
    if (!ranges.length) { setMsg("Nothing selected to remove."); return; }
    commit((c) => deleteTimeRanges(c, ranges));
    const removed = ranges.reduce((s, [a, b]) => s + (b - a), 0);
    setMsg(`Removed ${ranges.length} fillers (−${removed.toFixed(1)}s).`);
    setFillers(null);
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflowY: "auto", padding: 12, gap: 14 }}>
      <div>
        <SectionTitle>Silence</SectionTitle>
        <p style={hint}>Cut dead air between words and close the gaps.</p>
        <button onClick={removeSilences} disabled={busy !== null} style={primaryBtn}>
          {busy === "silence" ? "Scanning…" : "Remove silences"}
        </button>
      </div>

      <div style={{ height: 1, background: "var(--border-subtle)" }} />

      <div>
        <SectionTitle>Filler words</SectionTitle>
        <p style={hint}>Find “um”, “uh”, “you know”… then choose which to cut.</p>
        <button onClick={scanFillers} disabled={busy !== null} style={secondaryBtn}>
          {busy === "filler" ? "Scanning…" : "Scan for fillers"}
        </button>

        {fillers && (
          <div style={{ marginTop: 10, display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ maxHeight: 240, overflowY: "auto", display: "flex", flexDirection: "column", gap: 2 }}>
              {fillers.map((f, i) => (
                <label key={i} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11, padding: "2px 4px", color: "var(--text-body)" }}>
                  <input type="checkbox" checked={drop.has(i)} onChange={(e) => {
                    setDrop((prev) => {
                      const n = new Set(prev);
                      if (e.target.checked) n.add(i); else n.delete(i);
                      return n;
                    });
                  }} />
                  <span style={{ fontFamily: "var(--font-ibm-mono, monospace)", color: "var(--text-muted)", fontSize: 9.5 }}>{f.start.toFixed(1)}s</span>
                  <span style={{ fontWeight: 600 }}>{f.word}</span>
                </label>
              ))}
            </div>
            <button onClick={applyFillers} style={primaryBtn}>
              Remove {drop.size} selected
            </button>
          </div>
        )}
      </div>

      {msg && <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>{msg}</div>}
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <div style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em", color: "var(--text-primary)", marginBottom: 4 }}>{children}</div>;
}

const hint: React.CSSProperties = { fontSize: 11, color: "var(--text-muted)", margin: "0 0 8px", lineHeight: 1.5 };
const primaryBtn: React.CSSProperties = {
  width: "100%", padding: "7px 10px", fontSize: 12, fontWeight: 600, borderRadius: 6, cursor: "pointer",
  border: "1px solid var(--accent-blue)", background: "var(--accent-blue)", color: "#fff",
};
const secondaryBtn: React.CSSProperties = {
  width: "100%", padding: "7px 10px", fontSize: 12, fontWeight: 500, borderRadius: 6, cursor: "pointer",
  border: "1px solid var(--border-subtle)", background: "transparent", color: "var(--text-body)",
};
