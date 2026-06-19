"use client";

import { useEffect, useRef, useState } from "react";
import { api, getScriptDraft, saveScriptDraft } from "@/lib/api";
import { SparkleIcon } from "@/components/layout/icons";

interface StoryBeat {
  beat: string;
  text: string;
  visual: string;
  duration: number;
}

interface ScriptResult {
  hook_variants: string[];
  body: string;
  cta: string;
  full_script: string;
  storyboard: StoryBeat[];
}

interface Props {
  videoId: string;
  onScriptGenerated?: (script: ScriptResult) => void;
  onRenderStarted?: () => void;
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

const TONES = ["engaging", "educational", "humorous", "urgent", "inspirational", "conversational"];

const PLATFORMS = [
  { id: "instagram_reels", label: "Reels" },
  { id: "tiktok", label: "TikTok" },
  { id: "youtube_shorts", label: "Shorts" },
] as const;

const CAPTION_STYLES = [
  { id: "karaoke", label: "Karaoke" },
  { id: "block", label: "Block" },
  { id: "none", label: "None" },
] as const;

export function ScriptGenerator({ videoId, onScriptGenerated, onRenderStarted }: Props) {
  // Step 1 — inputs
  const [idea, setIdea] = useState("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState("engaging");
  const [duration, setDuration] = useState(60);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

  // Flow state
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [script, setScript] = useState<ScriptResult | null>(null);

  // Step 2 — editable script
  const [editedScript, setEditedScript] = useState("");

  // Step 3 — editable storyboard beats + generated images
  const [editedBeats, setEditedBeats] = useState<StoryBeat[]>([]);
  const [beatImages, setBeatImages] = useState<(string | null)[]>([]);
  const [generatingImages, setGeneratingImages] = useState(false);

  // Step 3 — production
  const [platform, setPlatform] = useState<string>("instagram_reels");
  const [captionStyle, setCaptionStyle] = useState<string>("karaoke");
  const [producing, setProducing] = useState(false);
  const [produceStep, setProduceStep] = useState("");
  const [produceError, setProduceError] = useState("");
  const [renderStarted, setRenderStarted] = useState(false);

  // ── Resume the saved working state on mount, and autosave every edit so the
  // flow survives leaving the studio (tab switch or navigating away). Source of
  // truth is the backend, not a stale prop, so a remount always hydrates fresh.
  const [hydratedVideoId, setHydratedVideoId] = useState<string | null>(null);
  const hydrated = useRef(false);
  const hydrating = hydratedVideoId !== videoId;

  useEffect(() => {
    let cancelled = false;
    hydrated.current = false;
    getScriptDraft(videoId)
      .then((res) => {
        if (cancelled) return;
        const d = res.draft;
        if (d) {
          setIdea(d.idea ?? "");
          setAudience(d.audience ?? "");
          setTone(d.tone ?? "engaging");
          setDuration(d.duration ?? 60);
          setEditedScript(d.full_script ?? "");
          setEditedBeats((d.storyboard ?? []).map((b) => ({ ...b })));
          setBeatImages(d.storyboard_images ?? (d.storyboard ?? []).map(() => null));
          if (d.full_script || (d.storyboard?.length ?? 0) > 0) {
            setScript({ hook_variants: [], body: "", cta: "", full_script: d.full_script ?? "", storyboard: d.storyboard ?? [] });
          }
          setStep((d.step === 2 || d.step === 3 ? d.step : 1) as 1 | 2 | 3);
        } else if (res.script?.storyboard?.length) {
          // No draft but a script was generated before — resume from it.
          const s = res.script;
          setScript({ hook_variants: [], body: "", cta: "", full_script: s.full_script ?? "", storyboard: s.storyboard ?? [] });
          setEditedScript(s.full_script ?? "");
          setEditedBeats((s.storyboard ?? []).map((b) => ({ ...b })));
          setBeatImages(res.storyboard_images?.length ? res.storyboard_images : (s.storyboard ?? []).map(() => null));
          setStep(3);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (cancelled) return;
        hydrated.current = true;
        setHydratedVideoId(videoId);
      });
    return () => { cancelled = true; };
  }, [videoId]);

  // Debounced autosave of the full working state.
  useEffect(() => {
    if (!hydrated.current) return;
    if (!idea.trim() && !editedScript.trim() && editedBeats.length === 0) return;
    const t = setTimeout(() => {
      saveScriptDraft(videoId, {
        idea, audience, tone, duration, step,
        full_script: editedScript,
        storyboard: editedBeats,
        storyboard_images: beatImages,
      }).catch(() => {});
    }, 700);
    return () => clearTimeout(t);
  }, [videoId, idea, audience, tone, duration, step, editedScript, editedBeats, beatImages]);

  async function generate() {
    if (!idea.trim()) return;
    setGenerating(true);
    setGenerateError("");
    try {
      const result = await api.post<ScriptResult>(`/api/script/${videoId}/generate`, {
        idea,
        target_audience: audience,
        tone,
        duration_seconds: duration,
      });
      setScript(result);
      setEditedScript(result.full_script);
      setEditedBeats(result.storyboard.map((b) => ({ ...b })));
      setRenderStarted(false);
      setProduceError("");
      onScriptGenerated?.(result);
      setStep(2);
    } catch (e: unknown) {
      setGenerateError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setGenerating(false);
    }
  }

  async function goToStoryboard() {
    if (!script) return;
    setGeneratingImages(true);
    setBeatImages(editedBeats.map(() => null));
    setStep(3);
    try {
      const res = await api.post<{ image_urls: (string | null)[] }>(
        `/api/script/${videoId}/storyboard-images`,
        { beats: editedBeats },
      );
      setBeatImages(res.image_urls);
    } catch (e) {
      // images are optional — storyboard still usable without them
      console.warn("Storyboard image generation failed", e);
    } finally {
      setGeneratingImages(false);
    }
  }

  async function produce() {
    if (!script) return;
    setProducing(true);
    setProduceError("");
    setRenderStarted(false);
    try {
      setProduceStep("Generating voiceover…");
      const ttsRes = await fetch(`${BASE}/api/voice/${videoId}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: editedScript, voice_id: "Rachel" }),
      });
      if (!ttsRes.ok) throw new Error(`TTS failed: ${ttsRes.statusText}`);
      const { audio_url } = await ttsRes.json();
      if (!audio_url) throw new Error("Voiceover not available — add ELEVENLABS_API_KEY to backend .env");
      const voiceUrl = audio_url.startsWith("/") ? `${BASE}${audio_url}` : audio_url;

      setProduceStep("Rendering clip…");
      const renderRes = await fetch(`${BASE}/api/render/${videoId}/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          spec: { platform, caption_style: captionStyle, voice_url: voiceUrl, broll_urls: [] },
        }),
      });
      if (!renderRes.ok) throw new Error(`Render failed: ${renderRes.statusText}`);

      setRenderStarted(true);
      setProduceStep("");
      onRenderStarted?.();
    } catch (e: unknown) {
      setProduceError(e instanceof Error ? e.message : "Production failed");
    } finally {
      setProducing(false);
    }
  }

  function updateBeat(i: number, text: string) {
    setEditedBeats((prev) => prev.map((b, idx) => idx === i ? { ...b, text } : b));
  }

  // Storyboard approve/swap — reorder or drop a shot before render. Keep the
  // generated images aligned with their beats.
  function moveBeat(i: number, dir: -1 | 1) {
    const j = i + dir;
    if (j < 0 || j >= editedBeats.length) return;
    setEditedBeats((prev) => {
      const next = [...prev];
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
    setBeatImages((prev) => {
      const next = [...prev];
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
  }

  function removeBeat(i: number) {
    setEditedBeats((prev) => prev.filter((_, idx) => idx !== i));
    setBeatImages((prev) => prev.filter((_, idx) => idx !== i));
  }

  function reset() {
    setScript(null);
    setStep(1);
    setRenderStarted(false);
    setProduceError("");
    setEditedScript("");
    setEditedBeats([]);
    setBeatImages([]);
    setGeneratingImages(false);
  }

  if (hydrating) {
    return (
      <div style={{ padding: 20, fontSize: 12, color: "var(--text-muted)" }}>
        Loading…
      </div>
    );
  }

  // ── Step 1: Idea form ───────────────────────────────────────────────────────
  if (step === 1) {
    return (
      <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <SparkleIcon size={14} style={{ color: "var(--accent-violet)" }} />
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>Script Generator</span>
        </div>

        <div>
          <label style={labelStyle}>Your idea or brief</label>
          <textarea
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            placeholder="e.g. A jewellery brand ad showing how wearing gold necklaces transforms your confidence"
            rows={4}
            style={{ ...inputStyle, resize: "none" }}
          />
        </div>

        <div>
          <label style={labelStyle}>Target audience</label>
          <input
            value={audience}
            onChange={(e) => setAudience(e.target.value)}
            placeholder="e.g. Women 25-40 interested in luxury fashion"
            style={inputStyle}
          />
        </div>

        <div>
          <label style={labelStyle}>Tone</label>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {TONES.map((t) => (
              <button key={t} onClick={() => setTone(t)} style={{
                padding: "4px 12px", borderRadius: 5, fontSize: 11,
                background: tone === t ? "var(--accent-violet)" : "var(--elevated)",
                border: `1px solid ${tone === t ? "var(--accent-violet)" : "var(--border-subtle)"}`,
                color: tone === t ? "#fff" : "var(--text-muted)",
                cursor: "pointer", textTransform: "capitalize",
              }}>
                {t}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label style={labelStyle}>Duration: {duration}s</label>
          <input type="range" min={15} max={180} step={5} value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            style={{ width: "100%" }}
          />
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-muted)", marginTop: 2 }}>
            <span>15s</span><span>60s</span><span>180s</span>
          </div>
        </div>

        {generateError && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{generateError}</div>}

        <button onClick={generate} disabled={generating || !idea.trim()} style={{
          display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
          background: generating || !idea.trim() ? "var(--elevated)" : "var(--accent-violet)",
          border: "none", borderRadius: 7, padding: "10px",
          fontSize: 13, fontWeight: 600,
          color: generating || !idea.trim() ? "var(--text-muted)" : "#fff",
          cursor: generating || !idea.trim() ? "not-allowed" : "pointer",
        }}>
          <SparkleIcon size={14} style={{ color: generating || !idea.trim() ? "var(--text-muted)" : "#fff" }} />
          {generating ? "Generating…" : "Generate Script"}
        </button>
      </div>
    );
  }

  // ── Step 2: Script review ───────────────────────────────────────────────────
  if (step === 2) {
    return (
      <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
        <StepIndicator step={step} />

        <div>
          <label style={labelStyle}>Script — edit as needed before continuing</label>
          <textarea
            value={editedScript}
            onChange={(e) => setEditedScript(e.target.value)}
            rows={10}
            style={{ ...inputStyle, resize: "vertical", lineHeight: 1.7 }}
          />
        </div>

        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setStep(1)} style={ghostBtn}>← Back</button>
          <button
            onClick={goToStoryboard}
            disabled={!editedScript.trim()}
            style={{
              flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
              background: !editedScript.trim() ? "var(--elevated)" : "var(--accent-violet)",
              border: "none", borderRadius: 7, padding: "10px",
              fontSize: 13, fontWeight: 600,
              color: !editedScript.trim() ? "var(--text-muted)" : "#fff",
              cursor: !editedScript.trim() ? "not-allowed" : "pointer",
            }}
          >
            Generate Storyboard →
          </button>
        </div>

        <button onClick={reset} style={ghostBtn}>Start over</button>
      </div>
    );
  }

  // ── Step 3: Storyboard + Generate Clip ──────────────────────────────────────
  if (step === 3) {
    return (
      <div style={{ padding: 20, display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
        <style>{`@keyframes shimmer { 0%{background-position:200% 0} 100%{background-position:-200% 0} }`}</style>
        <StepIndicator step={step} />

        <div>
          <div style={sectionLabel}>Storyboard — edit spoken text if needed</div>
          {editedBeats.map((beat, i) => (
            <div key={i} style={{
              marginBottom: 8, padding: "10px 12px",
              background: "var(--elevated)", border: "1px solid var(--border-subtle)", borderRadius: 8,
            }}>
              {/* Generated storyboard image */}
              {(generatingImages || beatImages[i]) && (
                <div style={{ marginBottom: 8, borderRadius: 6, overflow: "hidden", position: "relative", aspectRatio: "9/16", maxHeight: 180, background: "var(--surface)" }}>
                  {beatImages[i] ? (
                    <img
                      src={beatImages[i]!.startsWith("/") ? `${BASE}${beatImages[i]}` : beatImages[i]!}
                      alt={beat.visual}
                      style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
                    />
                  ) : (
                    <div style={{
                      width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center",
                      background: "linear-gradient(135deg, var(--elevated) 25%, var(--surface) 50%, var(--elevated) 75%)",
                      backgroundSize: "200% 200%",
                      animation: "shimmer 1.5s infinite",
                    }}>
                      <span style={{ fontSize: 10, color: "var(--text-muted)" }}>Generating…</span>
                    </div>
                  )}
                </div>
              )}

              <div style={{ display: "flex", alignItems: "flex-start", gap: 10, marginBottom: 6 }}>
                <div style={{
                  fontSize: 9, fontWeight: 700, color: "var(--accent-violet)",
                  background: "rgba(123,92,240,0.12)", borderRadius: 4,
                  padding: "2px 7px", whiteSpace: "nowrap", textTransform: "uppercase", flexShrink: 0,
                }}>
                  {beat.beat}
                </div>
                <div style={{ fontSize: 10, color: "var(--text-muted)", marginLeft: "auto", whiteSpace: "nowrap", flexShrink: 0 }}>
                  {beat.duration}s
                </div>
                {/* Approve/swap controls — reorder or drop this shot before render */}
                <div style={{ display: "flex", gap: 3, flexShrink: 0 }}>
                  <button onClick={() => moveBeat(i, -1)} disabled={i === 0} title="Move up" style={beatCtrlBtn(i === 0)}>↑</button>
                  <button onClick={() => moveBeat(i, 1)} disabled={i === editedBeats.length - 1} title="Move down" style={beatCtrlBtn(i === editedBeats.length - 1)}>↓</button>
                  <button onClick={() => removeBeat(i)} disabled={editedBeats.length <= 1} title="Remove shot" style={beatCtrlBtn(editedBeats.length <= 1, true)}>✕</button>
                </div>
              </div>
              <textarea
                value={beat.text}
                onChange={(e) => updateBeat(i, e.target.value)}
                rows={2}
                style={{ ...inputStyle, fontSize: 12, resize: "none", marginBottom: 5, padding: "5px 8px" }}
              />
              <div style={{ fontSize: 10, color: "var(--text-muted)", lineHeight: 1.4 }}>
                📹 {beat.visual}
              </div>
            </div>
          ))}
        </div>

        {/* Platform */}
        <div>
          <div style={sectionLabel}>Platform</div>
          <div style={{ display: "flex", gap: 6 }}>
            {PLATFORMS.map((p) => (
              <button key={p.id} onClick={() => setPlatform(p.id)} style={{
                flex: 1, padding: "5px 0", fontSize: 11, borderRadius: 5,
                border: `1px solid ${platform === p.id ? "var(--accent-blue)60" : "var(--border-subtle)"}`,
                background: platform === p.id ? "var(--accent-blue)18" : "transparent",
                color: platform === p.id ? "var(--accent-blue)" : "var(--text-muted)",
                cursor: "pointer",
              }}>
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Captions */}
        <div>
          <div style={sectionLabel}>Captions</div>
          <div style={{ display: "flex", gap: 6 }}>
            {CAPTION_STYLES.map((c) => (
              <button key={c.id} onClick={() => setCaptionStyle(c.id)} style={{
                flex: 1, padding: "5px 0", fontSize: 11, borderRadius: 5,
                border: `1px solid ${captionStyle === c.id ? "var(--accent-violet)60" : "var(--border-subtle)"}`,
                background: captionStyle === c.id ? "var(--accent-violet)18" : "transparent",
                color: captionStyle === c.id ? "var(--accent-violet)" : "var(--text-muted)",
                cursor: "pointer",
              }}>
                {c.label}
              </button>
            ))}
          </div>
        </div>

        {/* Progress / errors */}
        {produceStep && (
          <div style={{ fontSize: 11, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 7, height: 7, borderRadius: "50%", background: "var(--accent-blue)", display: "inline-block", flexShrink: 0 }} />
            {produceStep}
          </div>
        )}
        {produceError && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{produceError}</div>}
        {renderStarted && (
          <div style={{ fontSize: 11, color: "var(--accent-teal)" }}>
            Rendering started — check the Log tab for progress.
          </div>
        )}

        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setStep(2)} style={{ ...ghostBtn, flexShrink: 0 }}>← Back</button>
          <button
            onClick={produce}
            disabled={producing || renderStarted}
            style={{
              flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
              background: producing || renderStarted ? "var(--elevated)" : "var(--accent-blue)",
              border: "none", borderRadius: 7, padding: "10px",
              fontSize: 13, fontWeight: 600,
              color: producing || renderStarted ? "var(--text-muted)" : "#fff",
              cursor: producing || renderStarted ? "not-allowed" : "pointer",
            }}
          >
            <SparkleIcon size={14} style={{ color: producing || renderStarted ? "var(--text-muted)" : "#fff" }} />
            {producing ? (produceStep || "Working…") : renderStarted ? "Rendering…" : "Generate Clip"}
          </button>
        </div>

        <button onClick={reset} style={ghostBtn}>Start over</button>
      </div>
    );
  }

  return null;
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "7px 10px",
  color: "var(--text-primary)",
  fontSize: 13,
  outline: "none",
  boxSizing: "border-box",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 11,
  color: "var(--text-muted)",
  marginBottom: 6,
};

const sectionLabel: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 700,
  textTransform: "uppercase",
  letterSpacing: "0.06em",
  color: "var(--text-muted)",
  marginBottom: 8,
};

const ghostBtn: React.CSSProperties = {
  background: "none",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "7px 14px",
  fontSize: 12,
  color: "var(--text-muted)",
  cursor: "pointer",
};

// Step indicator — hoisted out of the component (stable identity across renders)
function StepIndicator({ step }: { step: 1 | 2 | 3 }) {
  const labels = ["Input", "Script", "Storyboard"];
  return (
    <div style={{ display: "flex", alignItems: "center", marginBottom: 16 }}>
      {labels.map((label, i) => {
        const n = (i + 1) as 1 | 2 | 3;
        const active = step === n;
        const done = step > n;
        return (
          <div key={label} style={{ display: "flex", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
              <div style={{
                width: 18, height: 18, borderRadius: "50%", flexShrink: 0,
                background: active ? "var(--accent-violet)" : done ? "var(--accent-teal)" : "var(--border-subtle)",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 9, fontWeight: 700, color: active || done ? "#fff" : "var(--text-muted)",
              }}>
                {done ? "✓" : n}
              </div>
              <span style={{ fontSize: 10, fontWeight: active ? 600 : 400, color: active ? "var(--text-primary)" : "var(--text-muted)" }}>
                {label}
              </span>
            </div>
            {i < labels.length - 1 && (
              <div style={{ width: 18, height: 1, background: "var(--border-subtle)", margin: "0 6px" }} />
            )}
          </div>
        );
      })}
    </div>
  );
}

function beatCtrlBtn(disabled: boolean, danger = false): React.CSSProperties {
  return {
    width: 20,
    height: 20,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    fontSize: 11,
    lineHeight: 1,
    borderRadius: 4,
    border: "1px solid var(--border-subtle)",
    background: "transparent",
    color: disabled ? "var(--border-subtle)" : danger ? "var(--destructive)" : "var(--text-muted)",
    cursor: disabled ? "not-allowed" : "pointer",
  };
}
