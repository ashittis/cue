"use client";
/**
 * Suggestion panel — opens when an opt-in AI marker is selected on the timeline.
 *
 * Shows the concept and the *why*, lets the user Generate/Regenerate a preview
 * (reusing the existing b-roll generation; the preview arrives over WS), then
 * Approve (materializes a non-destructive v2 layer over the footage) or Reject.
 * Nothing is placed on the timeline until Approve — the footage stays untouched.
 */
import { ProjectVideo } from "@/types/project";
import { useEdlStore } from "@/store/edl";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

function absolute(url: string | null | undefined): string | null {
  if (!url) return null;
  return url.startsWith("/") ? `${BASE}${url}` : url;
}

export function SuggestionPanel({ video }: { video: ProjectVideo }) {
  const {
    edl, selectedSuggestionId, previews, generatingSuggestionId,
    generateForSuggestion, approveSuggestion, rejectSuggestion, selectSuggestion, setPlayhead,
  } = useEdlStore();

  const sug = edl?.suggestions.find((s) => s.id === selectedSuggestionId);
  if (!sug) return null;

  // Preview: library asset (retrieve) is pre-previewed; generated previews come from
  // the live WS map first, then the persisted segment opportunity as a fallback.
  const key = `${sug.segment_id}-${sug.opportunity_index}`;
  const segGenerated = video.segments
    ?.find((s) => s.id === sug.segment_id)
    ?.broll_opportunities?.[sug.opportunity_index]?.generated_url;
  const previewUrl =
    sug.source === "retrieve" ? sug.asset_url : (previews[key] ?? segGenerated ?? null);
  const previewSrc = absolute(previewUrl);
  const busy = generatingSuggestionId === sug.id;
  const approved = sug.status === "approved";

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflowY: "auto" }}>
      {/* header */}
      <div style={{ padding: "12px 14px", borderBottom: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 11, fontWeight: 700, color: "var(--accent-violet)" }}>✨ AI SUGGESTION</span>
        <div style={{ flex: 1 }} />
        <button onClick={() => selectSuggestion(null)} style={iconBtn}>✕</button>
      </div>

      <div style={{ padding: 14, display: "flex", flexDirection: "column", gap: 14 }}>
        {/* concept + why */}
        <div>
          <div style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)", lineHeight: 1.4 }}>{sug.concept}</div>
          <button
            onClick={() => setPlayhead(sug.timeline_start)}
            style={{ marginTop: 4, fontSize: 10, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)", background: "none", border: "none", cursor: "pointer", padding: 0 }}
          >
            {sug.timeline_start.toFixed(1)}s → {sug.timeline_end.toFixed(1)}s · jump
          </button>
        </div>
        {sug.reason && (
          <div style={{ fontSize: 12, color: "var(--text-body)", lineHeight: 1.5, padding: "10px 12px", background: "rgba(139,107,255,0.08)", border: "1px solid rgba(139,107,255,0.2)", borderRadius: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 700, color: "var(--accent-violet)", textTransform: "uppercase", letterSpacing: "0.05em" }}>Why</span>
            <div style={{ marginTop: 4 }}>{sug.reason}</div>
          </div>
        )}

        {/* preview */}
        <div style={{ aspectRatio: "9/16", maxHeight: 280, borderRadius: 8, overflow: "hidden", background: "var(--bg-base)", border: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", justifyContent: "center" }}>
          {previewSrc ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img src={previewSrc} alt={sug.concept} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          ) : (
            <span style={{ fontSize: 11, color: "var(--text-muted)", textAlign: "center", padding: 16 }}>
              {busy ? "Generating a concept…" : "No preview yet — generate one"}
            </span>
          )}
        </div>

        {/* actions */}
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {sug.source !== "retrieve" && (
            <button
              onClick={() => generateForSuggestion(sug)}
              disabled={busy}
              style={{ ...btn, background: "var(--elevated)", color: "var(--text-body)", border: "1px solid var(--border-subtle)" }}
            >
              {busy ? "Generating…" : previewSrc ? "↻ Regenerate" : "Generate concept"}
            </button>
          )}
          {previewSrc && !approved && (
            <button
              onClick={() => approveSuggestion(sug.id, previewUrl!)}
              style={{ ...btn, background: "var(--accent-teal)", color: "#0A0A0F", border: "none", fontWeight: 600 }}
            >
              ✓ Approve → add layer
            </button>
          )}
          {approved && (
            <div style={{ fontSize: 12, color: "var(--accent-teal)", textAlign: "center" }}>✓ Added as a layer</div>
          )}
          <button
            onClick={() => rejectSuggestion(sug.id)}
            style={{ ...btn, background: "none", color: "var(--text-muted)", border: "1px solid var(--border-subtle)" }}
          >
            {approved ? "Remove layer" : "Reject"}
          </button>
        </div>

        <div style={{ fontSize: 10, color: "var(--text-muted)", lineHeight: 1.5 }}>
          Approving adds a non-destructive layer above your footage — the dialogue underneath keeps playing. Move, trim, or delete it like any clip.
        </div>
      </div>
    </div>
  );
}

const btn: React.CSSProperties = {
  padding: "10px 14px", borderRadius: 7, fontSize: 13, cursor: "pointer", textAlign: "center",
};
const iconBtn: React.CSSProperties = {
  width: 22, height: 22, borderRadius: 5, border: "1px solid var(--border-subtle)",
  background: "transparent", color: "var(--text-muted)", cursor: "pointer", fontSize: 11,
};
