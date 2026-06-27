"use client";
/**
 * Pipeline B — clip → storyboard panel.
 *
 * Gemini *watches* the selected clip, transcribes it, and turns it into an
 * archetype-shaped storyboard (one Transcribe step). The user then generates one
 * image per beat through the existing storyboard-images endpoint (same Imagen +
 * Bible-consistency path Pipeline A uses). Everything is grounded in what the clip
 * actually says and shows — no typed idea required.
 */
import { useState } from "react";
import { analyseClip, generateStoryboardImages, mediaUrl, type StoryboardBeat } from "@/lib/api";

const ACCENT = "var(--accent-blue)";

export function ClipStoryboardPanel({ videoId }: { videoId: string }) {
  const [beats, setBeats] = useState<StoryboardBeat[] | null>(null);
  const [transcript, setTranscript] = useState("");
  const [images, setImages] = useState<(string | null)[]>([]);
  const [busy, setBusy] = useState<"transcribe" | "images" | null>(null);
  const [error, setError] = useState("");

  async function transcribe() {
    setBusy("transcribe");
    setError("");
    setImages([]);
    try {
      const res = await analyseClip(videoId);
      setBeats(res.storyboard);
      setTranscript(res.transcript);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Clip analysis failed");
    } finally {
      setBusy(null);
    }
  }

  async function makeImages() {
    if (!beats?.length) return;
    setBusy("images");
    setError("");
    setImages(beats.map(() => null));
    try {
      const res = await generateStoryboardImages(videoId, beats);
      setImages(res.image_urls);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Image generation failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", overflowY: "auto", padding: 12, gap: 14 }}>
      <div>
        <div style={{ fontSize: 13, fontWeight: 700, color: "var(--text-primary)" }}>Clip storyboard</div>
        <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
          Gemini watches this clip, transcribes it, and storyboards it. Then generate a frame per beat.
        </div>
      </div>

      <button
        onClick={transcribe}
        disabled={busy !== null}
        style={primaryBtn(busy === null)}
      >
        {busy === "transcribe" ? "Watching the clip…" : beats ? "Re-transcribe clip" : "Transcribe clip → storyboard"}
      </button>

      {error && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{error}</div>}

      {transcript && (
        <div style={{
          fontSize: 11, color: "var(--text-muted)", background: "var(--surface)",
          border: "1px solid var(--border-subtle)", borderRadius: 8, padding: 10, lineHeight: 1.5,
          maxHeight: 120, overflowY: "auto",
        }}>
          {transcript}
        </div>
      )}

      {beats && beats.length > 0 && (
        <>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {beats.map((b, i) => (
              <div key={i} style={{
                border: "1px solid var(--border-subtle)", borderRadius: 8, padding: 10,
                display: "flex", flexDirection: "column", gap: 6, background: "var(--surface)",
              }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span style={{ fontSize: 10, fontWeight: 700, textTransform: "uppercase", color: ACCENT }}>{b.beat}</span>
                  <span style={{ fontSize: 10, color: "var(--text-muted)" }}>{b.duration}s</span>
                </div>
                <div style={{ fontSize: 12, color: "var(--text-primary)" }}>{b.text}</div>
                <div style={{ fontSize: 11, color: "var(--text-muted)", fontStyle: "italic" }}>{b.visual}</div>
                {images[i] && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={mediaUrl(images[i] as string)} alt={`Beat ${i + 1}`}
                       style={{ width: "100%", borderRadius: 6, marginTop: 4 }} />
                )}
                {busy === "images" && !images[i] && (
                  <div style={{ fontSize: 10, color: "var(--text-muted)" }}>Generating…</div>
                )}
              </div>
            ))}
          </div>

          <button onClick={makeImages} disabled={busy !== null} style={primaryBtn(busy === null)}>
            {busy === "images" ? "Generating frames…" : "Generate images"}
          </button>
        </>
      )}
    </div>
  );
}

function primaryBtn(enabled: boolean): React.CSSProperties {
  return {
    padding: "9px 14px", borderRadius: 8, border: "none",
    background: enabled ? ACCENT : "var(--border-strong)",
    color: "#fff", fontSize: 12, fontWeight: 600,
    cursor: enabled ? "pointer" : "default", width: "100%",
  };
}
