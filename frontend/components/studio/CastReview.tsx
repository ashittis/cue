"use client";

import { useEffect, useRef, useState } from "react";
import {
  extractCast, getCast, generateCastReferences,
  patchCastEntity, regenerateCastReference,
  type CastEntity, type CastKind, type CastResponse,
} from "@/lib/api";
import { SparkleIcon } from "@/components/layout/icons";

interface Props {
  videoId: string;
  onProceed: () => void;
  onBack: () => void;
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

const EMPTY: CastResponse = { characters: [], locations: [], props: [] };

/**
 * Cast & Locations review — sits between script editing and frame generation.
 * Extracts the cast the storyboard needs, kicks off one canonical reference per
 * entity, and lets the user edit or regenerate each before burning generation
 * budget on all the beat frames. Catching a bad face here is cheap.
 */
export function CastReview({ videoId, onProceed, onBack }: Props) {
  const [cast, setCast] = useState<CastResponse>(EMPTY);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<Record<string, boolean>>({});
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const all = [
    ...cast.characters.map((e) => ({ kind: "character" as CastKind, e })),
    ...cast.locations.map((e) => ({ kind: "location" as CastKind, e })),
    ...cast.props.map((e) => ({ kind: "prop" as CastKind, e })),
  ];
  const pending = all.filter((x) => !x.e.reference_url).length;

  // Extract the cast on mount, then start generating references in the background.
  // `loading` starts true, so no synchronous setState is needed here.
  useEffect(() => {
    let cancelled = false;
    extractCast(videoId)
      .then(async (res) => {
        if (cancelled) return;
        setCast(res);
        const total = res.characters.length + res.locations.length + res.props.length;
        if (total > 0) {
          await generateCastReferences(videoId).catch(() => {});
        }
      })
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Cast extraction failed"))
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [videoId]);

  // Poll for references landing while any entity still lacks one (bg generation).
  useEffect(() => {
    if (loading || pending === 0) {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
      return;
    }
    if (pollRef.current) return;
    pollRef.current = setInterval(() => {
      getCast(videoId).then(setCast).catch(() => {});
    }, 2500);
    return () => {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    };
  }, [videoId, loading, pending]);

  function patchLocal(kind: CastKind, id: string, patch: Partial<CastEntity>) {
    setCast((prev) => {
      const key = (kind + "s") as "characters" | "locations" | "props";
      return { ...prev, [key]: prev[key].map((e) => (e.id === id ? { ...e, ...patch } : e)) };
    });
  }

  async function regen(kind: CastKind, id: string) {
    setBusy((b) => ({ ...b, [id]: true }));
    try {
      const res = await regenerateCastReference(videoId, kind, id);
      patchLocal(kind, id, { reference_url: res.reference_url });
    } catch {
      /* leave the old reference in place */
    } finally {
      setBusy((b) => ({ ...b, [id]: false }));
    }
  }

  function saveField(kind: CastKind, id: string, patch: { name?: string; description?: string }) {
    patchCastEntity(videoId, kind, id, patch).catch(() => {});
  }

  return (
    <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 14, overflowY: "auto", height: "100%" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <SparkleIcon size={14} style={{ color: "var(--accent-violet)" }} />
        <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>Cast & Locations</span>
        {pending > 0 && (
          <span style={{ fontSize: 10, color: "var(--text-muted)", marginLeft: "auto" }}>
            Generating {pending} reference{pending === 1 ? "" : "s"}…
          </span>
        )}
      </div>

      <p style={{ fontSize: 11, color: "var(--text-muted)", lineHeight: 1.5, margin: 0 }}>
        These recurring people, places, and props were pulled from your storyboard. Each gets one
        canonical reference reused across every shot for consistency. Fix anything off here before
        generating frames.
      </p>

      {loading && (
        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Analysing storyboard…</div>
      )}
      {error && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{error}</div>}

      {!loading && all.length === 0 && !error && (
        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
          No recurring cast detected — your storyboard is mostly environmental. You can proceed
          straight to frame generation.
        </div>
      )}

      {all.map(({ kind, e }) => (
        <div key={e.id} style={{
          display: "flex", gap: 10, padding: "10px 12px",
          background: "var(--elevated)", border: "1px solid var(--border-subtle)", borderRadius: 8,
        }}>
          <div style={{
            width: 54, height: 96, flexShrink: 0, borderRadius: 6, overflow: "hidden",
            background: "var(--surface)", display: "flex", alignItems: "center", justifyContent: "center",
          }}>
            {e.reference_url ? (
              <img
                src={e.reference_url.startsWith("/") ? `${BASE}${e.reference_url}` : e.reference_url}
                alt={e.name}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
              />
            ) : (
              <span style={{ fontSize: 9, color: "var(--text-muted)" }}>…</span>
            )}
          </div>

          <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 5 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <span style={kindTag(kind)}>{kind}</span>
              {e.source === "manual" && (
                <span style={{ fontSize: 9, color: "var(--text-muted)" }}>edited</span>
              )}
            </div>
            <input
              defaultValue={e.name}
              onBlur={(ev) => {
                const v = ev.target.value.trim();
                if (v && v !== e.name) { patchLocal(kind, e.id, { name: v, source: "manual" }); saveField(kind, e.id, { name: v }); }
              }}
              style={{ ...inputStyle, fontSize: 12, fontWeight: 600, padding: "4px 7px" }}
            />
            <textarea
              defaultValue={e.description ?? ""}
              placeholder="Visual description"
              rows={2}
              onBlur={(ev) => {
                const v = ev.target.value;
                if (v !== (e.description ?? "")) { patchLocal(kind, e.id, { description: v, source: "manual" }); saveField(kind, e.id, { description: v }); }
              }}
              style={{ ...inputStyle, fontSize: 11, resize: "none", padding: "4px 7px" }}
            />
            <button
              onClick={() => regen(kind, e.id)}
              disabled={busy[e.id]}
              style={{
                alignSelf: "flex-start", fontSize: 10, padding: "3px 9px", borderRadius: 5,
                border: "1px solid var(--border-subtle)", background: "transparent",
                color: busy[e.id] ? "var(--text-muted)" : "var(--accent-violet)",
                cursor: busy[e.id] ? "wait" : "pointer",
              }}
            >
              {busy[e.id] ? "Regenerating…" : "↻ Regenerate reference"}
            </button>
          </div>
        </div>
      ))}

      <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
        <button onClick={onBack} style={ghostBtn}>← Back</button>
        <button
          onClick={onProceed}
          disabled={loading}
          style={{
            flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
            background: loading ? "var(--elevated)" : "var(--accent-violet)",
            border: "none", borderRadius: 7, padding: "10px",
            fontSize: 13, fontWeight: 600, color: loading ? "var(--text-muted)" : "#fff",
            cursor: loading ? "not-allowed" : "pointer",
          }}
        >
          Generate Frames →
        </button>
      </div>
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--surface)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  color: "var(--text-primary)",
  outline: "none",
  boxSizing: "border-box",
};

const ghostBtn: React.CSSProperties = {
  background: "none",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "7px 14px",
  fontSize: 12,
  color: "var(--text-muted)",
  cursor: "pointer",
  flexShrink: 0,
};

function kindTag(kind: CastKind): React.CSSProperties {
  const color = kind === "character" ? "var(--accent-violet)"
    : kind === "location" ? "var(--accent-blue)" : "var(--accent-teal)";
  return {
    fontSize: 9, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em",
    color, background: "rgba(123,92,240,0.12)", borderRadius: 4, padding: "2px 7px",
  };
}
