"use client";

import { useState } from "react";
import { api } from "@/lib/api";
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

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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
  // Step 1 inputs
  const [idea, setIdea] = useState("");
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState("engaging");
  const [duration, setDuration] = useState(60);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

  // Step state
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [script, setScript] = useState<ScriptResult | null>(null);

  // Step 2
  const [editedScript, setEditedScript] = useState("");
  const [selectedHook, setSelectedHook] = useState(0);

  // Step 3 production
  const [platform, setPlatform] = useState<string>("instagram_reels");
  const [captionStyle, setCaptionStyle] = useState<string>("karaoke");
  const [producing, setProducing] = useState(false);
  const [produceStep, setProduceStep] = useState("");
  const [produceError, setProduceError] = useState("");
  const [renderStarted, setRenderStarted] = useState(false);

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
        hook_variants: 3,
      });
      setScript(result);
      setEditedScript(result.full_script);
      setSelectedHook(0);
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

  // ── Step indicator ──────────────────────────────────────────────────────────
  function StepIndicator() {
    const steps = ["Idea", "Script", "Storyboard"];
    return (
      <div style={{ display: "flex", alignItems: "center", gap: 0, marginBottom: 16 }}>
        {steps.map((label, i) => {
          const n = (i + 1) as 1 | 2 | 3;
          const active = step === n;
          const done = step > n;
          return (
            <div key={label} style={{ display: "flex", alignItems: "center" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                <div style={{
                  width: 18, height: 18, borderRadius: "50%",
                  background: active ? "var(--accent-violet)" : done ? "var(--accent-teal)" : "var(--border-subtle)",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 9, fontWeight: 700, color: active || done ? "#fff" : "var(--text-muted)",
                  flexShrink: 0,
                }}>
                  {done ? "✓" : n}
                </div>
                <span style={{ fontSize: 10, color: active ? "var(--text-primary)" : "var(--text-muted)", fontWeight: active ? 600 : 400 }}>
                  {label}
                </span>
              </div>
              {i < steps.length - 1 && (
                <div style={{ width: 20, height: 1, background: "var(--border-subtle)", margin: "0 6px" }} />
              )}
            </div>
          );
        })}
      </div>
    );
  }

  // ── Step 1: Idea form ───────────────────────────────────────────────────────
  if (step === 1) {
    return (
      <div style={{ padding: "20px", display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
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
              <button
                key={t}
                onClick={() => setTone(t)}
                style={{
                  padding: "4px 12px", borderRadius: 5, fontSize: 11,
                  background: tone === t ? "var(--accent-violet)" : "var(--elevated)",
                  border: `1px solid ${tone === t ? "var(--accent-violet)" : "var(--border-subtle)"}`,
                  color: tone === t ? "#fff" : "var(--text-muted)",
                  cursor: "pointer", textTransform: "capitalize",
                }}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label style={labelStyle}>Duration: {duration}s</label>
          <input
            type="range" min={15} max={180} step={5} value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            style={{ width: "100%" }}
          />
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "var(--text-muted)", marginTop: 2 }}>
            <span>15s</span><span>60s</span><span>180s</span>
          </div>
        </div>

        {generateError && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{generateError}</div>}

        <button
          onClick={generate}
          disabled={generating || !idea.trim()}
          style={{
            display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
            background: generating || !idea.trim() ? "var(--elevated)" : "var(--accent-violet)",
            border: "none", borderRadius: 7, padding: "10px",
            fontSize: 13, fontWeight: 600,
            color: generating || !idea.trim() ? "var(--text-muted)" : "#fff",
            cursor: generating || !idea.trim() ? "not-allowed" : "pointer",
          }}
        >
          <SparkleIcon size={14} style={{ color: generating || !idea.trim() ? "var(--text-muted)" : "#fff" }} />
          {generating ? "Generating…" : "Generate Script"}
        </button>
      </div>
    );
  }

  // ── Step 2: Script review + hook picker ─────────────────────────────────────
  if (step === 2 && script) {
    return (
      <div style={{ padding: "20px", display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
        <StepIndicator />

        <div>
          <label style={labelStyle}>Script — edit as needed</label>
          <textarea
            value={editedScript}
            onChange={(e) => setEditedScript(e.target.value)}
            rows={8}
            style={{ ...inputStyle, resize: "vertical", lineHeight: 1.6 }}
          />
        </div>

        <div>
          <label style={labelStyle}>Hook variants — pick one to open with</label>
          {script.hook_variants.map((hook, i) => (
            <div
              key={i}
              onClick={() => {
                setSelectedHook(i);
                // Replace only the first line of editedScript with the selected hook
                const lines = editedScript.split("\n");
                lines[0] = hook;
                setEditedScript(lines.join("\n"));
              }}
              style={{
                padding: "10px 12px", borderRadius: 8, marginBottom: 8, cursor: "pointer",
                background: selectedHook === i ? "rgba(77,124,254,0.08)" : "var(--elevated)",
                border: `1px solid ${selectedHook === i ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                transition: "all 0.1s",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <div style={{
                  width: 18, height: 18, borderRadius: "50%",
                  background: selectedHook === i ? "var(--accent-blue)" : "var(--border-subtle)",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 9, fontWeight: 700, color: "#fff", flexShrink: 0,
                }}>
                  {i + 1}
                </div>
                <span style={{ fontSize: 10, color: "var(--text-muted)" }}>Hook {i + 1}</span>
              </div>
              <p style={{ fontSize: 12, color: "var(--text-body)", margin: 0, lineHeight: 1.5 }}>{hook}</p>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
          <button
            onClick={() => setStep(1)}
            style={{ ...ghostBtn, flex: "0 0 auto" }}
          >
            ← Back
          </button>
          <button
            onClick={() => setStep(3)}
            style={{
              flex: 1, display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
              background: "var(--accent-violet)", border: "none", borderRadius: 7,
              padding: "10px", fontSize: 13, fontWeight: 600, color: "#fff", cursor: "pointer",
            }}
          >
            View Storyboard →
          </button>
        </div>
      </div>
    );
  }

  // ── Step 3: Storyboard + Generate Clip ──────────────────────────────────────
  if (step === 3 && script) {
    return (
      <div style={{ padding: "20px", display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", height: "100%" }}>
        <StepIndicator />

        <div>
          <div style={sectionLabel}>Storyboard</div>
          {script.storyboard.map((beat, i) => (
            <div key={i} style={{
              display: "flex", gap: 10, marginBottom: 8,
              padding: "10px 12px",
              background: "var(--elevated)", border: "1px solid var(--border-subtle)", borderRadius: 8,
            }}>
              <div style={{
                fontSize: 9, fontWeight: 700, color: "var(--accent-violet)",
                background: "rgba(123,92,240,0.12)", borderRadius: 4,
                padding: "2px 7px", height: "fit-content", whiteSpace: "nowrap",
                textTransform: "uppercase", flexShrink: 0,
              }}>
                {beat.beat}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: 12, color: "var(--text-primary)", margin: "0 0 3px", lineHeight: 1.4 }}>
                  {i === 0 ? script.hook_variants[selectedHook] : beat.text}
                </p>
                <p style={{ fontSize: 10, color: "var(--text-muted)", margin: 0, lineHeight: 1.4 }}>
                  📹 {beat.visual}
                </p>
              </div>
              <div style={{ fontSize: 10, color: "var(--text-muted)", whiteSpace: "nowrap", alignSelf: "flex-start", marginTop: 2 }}>
                {beat.duration}s
              </div>
            </div>
          ))}
        </div>

        {/* Platform */}
        <div>
          <div style={sectionLabel}>Platform</div>
          <div style={{ display: "flex", gap: 6 }}>
            {PLATFORMS.map((p) => (
              <button
                key={p.id}
                onClick={() => setPlatform(p.id)}
                style={{
                  flex: 1, padding: "5px 0", fontSize: 11, borderRadius: 5,
                  border: `1px solid ${platform === p.id ? "var(--accent-blue)60" : "var(--border-subtle)"}`,
                  background: platform === p.id ? "var(--accent-blue)18" : "transparent",
                  color: platform === p.id ? "var(--accent-blue)" : "var(--text-muted)",
                  cursor: "pointer",
                }}
              >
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
              <button
                key={c.id}
                onClick={() => setCaptionStyle(c.id)}
                style={{
                  flex: 1, padding: "5px 0", fontSize: 11, borderRadius: 5,
                  border: `1px solid ${captionStyle === c.id ? "var(--accent-violet)60" : "var(--border-subtle)"}`,
                  background: captionStyle === c.id ? "var(--accent-violet)18" : "transparent",
                  color: captionStyle === c.id ? "var(--accent-violet)" : "var(--text-muted)",
                  cursor: "pointer",
                }}
              >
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

        {/* Actions */}
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setStep(2)} style={{ ...ghostBtn, flex: "0 0 auto" }}>
            ← Back
          </button>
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

        <button
          onClick={() => { setScript(null); setStep(1); setRenderStarted(false); setProduceError(""); }}
          style={ghostBtn}
        >
          Start over
        </button>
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
