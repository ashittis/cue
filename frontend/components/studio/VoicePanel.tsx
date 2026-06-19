"use client";

import { useState, useEffect } from "react";
import { api } from "@/lib/api";

interface Voice {
  id: string;
  name: string;
  category: string;
}

interface Props {
  videoId: string;
  transcript: string;
}

export function VoicePanel({ videoId, transcript }: Props) {
  const [voices, setVoices] = useState<Voice[]>([]);
  const [selectedVoice, setSelectedVoice] = useState("Rachel");
  const [generating, setGenerating] = useState(false);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<{ voices: Voice[] }>("/api/voice/voices")
      .then((data) => setVoices(data.voices))
      .catch(() => {});
  }, []);

  async function generate() {
    setGenerating(true);
    setError("");
    try {
      const result = await api.post<{ status: string; audio_url: string | null }>(
        `/api/voice/${videoId}/tts`,
        { text: transcript, voice_id: selectedVoice }
      );
      setAudioUrl(result.audio_url);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "TTS failed");
    } finally {
      setGenerating(false);
    }
  }

  const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

  return (
    <div style={{ padding: "16px", display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ fontSize: 11, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em", color: "var(--text-muted)" }}>
        Voice (ElevenLabs)
      </div>

      {voices.length > 0 && (
        <div>
          <label style={{ fontSize: 11, color: "var(--text-muted)", display: "block", marginBottom: 6 }}>Voice</label>
          <select
            value={selectedVoice}
            onChange={(e) => setSelectedVoice(e.target.value)}
            style={{
              width: "100%",
              background: "var(--elevated)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 6,
              padding: "7px 10px",
              color: "var(--text-primary)",
              fontSize: 13,
              outline: "none",
            }}
          >
            {voices.map((v) => (
              <option key={v.id} value={v.id}>{v.name}</option>
            ))}
          </select>
        </div>
      )}

      <button
        onClick={generate}
        disabled={generating || !transcript}
        style={{
          background: generating ? "var(--elevated)" : "var(--accent-blue)",
          border: "none",
          borderRadius: 6,
          padding: "8px",
          fontSize: 12,
          fontWeight: 600,
          color: generating ? "var(--text-muted)" : "#fff",
          cursor: generating ? "not-allowed" : "pointer",
        }}
      >
        {generating ? "Generating voiceover…" : "Generate voiceover"}
      </button>

      {audioUrl && (
        <div>
          <audio
            controls
            src={audioUrl.startsWith("/") ? `${BASE}${audioUrl}` : audioUrl}
            style={{ width: "100%", marginTop: 4 }}
          />
        </div>
      )}

      {!process.env.NEXT_PUBLIC_API_URL && (
        <div style={{ fontSize: 11, color: "var(--text-muted)", lineHeight: 1.5 }}>
          Add <code>ELEVENLABS_API_KEY</code> to backend .env to enable real TTS.
        </div>
      )}

      {error && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{error}</div>}
    </div>
  );
}
