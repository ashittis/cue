"use client";
import { useState, useRef, DragEvent } from "react";
import { ProjectVideo } from "@/types/project";
import { uploadFile, api } from "@/lib/api";
import { UploadIcon } from "@/components/layout/icons";

interface Props {
  video: ProjectVideo;
  onDone: () => void;
}

export function UploadPanel({ video, onDone }: Props) {
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [step, setStep] = useState<"idle" | "uploading" | "transcribing" | "analysing" | "done">("idle");
  const fileRef = useRef<HTMLInputElement>(null);

  async function handleFile(file: File) {
    setUploading(true);
    setError("");
    setStep("uploading");

    try {
      // Upload
      await uploadFile(`/api/upload/${video.id}/source`, file);
      setProgress(33);
      setStep("transcribing");

      // Transcribe
      await api.post(`/api/transcribe/${video.id}`, {});
      await pollStatus(video.id, "transcribed", 60);
      setProgress(66);
      setStep("analysing");

      // Analyse
      await api.post(`/api/analyse/${video.id}`, {});
      await pollStatus(video.id, "analysed", 120);
      setProgress(100);
      setStep("done");

      setTimeout(onDone, 800);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Processing failed");
      setStep("idle");
    } finally {
      setUploading(false);
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }

  return (
    <div style={{ padding: "40px 32px", display: "flex", flexDirection: "column", alignItems: "center", gap: 24 }}>
      {/* Drop zone */}
      <div
        onDragEnter={(e) => { e.preventDefault(); setDragging(true); }}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => !uploading && fileRef.current?.click()}
        style={{
          width: "100%",
          maxWidth: 520,
          border: `2px dashed ${dragging ? "var(--accent-teal)" : "var(--border-strong)"}`,
          borderRadius: 12,
          padding: "48px 32px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 12,
          cursor: uploading ? "default" : "pointer",
          background: dragging ? "rgba(0,212,168,0.04)" : "var(--surface)",
          transition: "all 0.15s",
        }}
      >
        <div style={{
          width: 48,
          height: 48,
          borderRadius: 12,
          background: "rgba(0,212,168,0.12)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}>
          <UploadIcon size={22} style={{ color: "var(--accent-teal)" }} />
        </div>
        <div style={{ textAlign: "center" }}>
          <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", marginBottom: 4 }}>
            {uploading ? "Processing…" : "Drop video here"}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {uploading ? getStepLabel(step) : "MP4, MOV, AVI, WebM · up to 2 GB"}
          </div>
        </div>
        {!uploading && (
          <span style={{
            fontSize: 12,
            color: "var(--accent-teal)",
            border: "1px solid var(--accent-teal)",
            borderRadius: 6,
            padding: "4px 14px",
          }}>
            Browse files
          </span>
        )}
      </div>

      <input
        ref={fileRef}
        type="file"
        accept="video/*"
        style={{ display: "none" }}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleFile(file);
        }}
      />

      {/* Progress */}
      {uploading && (
        <div style={{ width: "100%", maxWidth: 520 }}>
          <div style={{
            height: 4,
            background: "var(--border-subtle)",
            borderRadius: 2,
            overflow: "hidden",
          }}>
            <div style={{
              height: "100%",
              width: `${progress}%`,
              background: "var(--accent-teal)",
              borderRadius: 2,
              transition: "width 0.4s ease",
            }} />
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", marginTop: 8, fontSize: 11, color: "var(--text-muted)" }}>
            {["Upload", "Transcribe", "Analyse"].map((s, i) => (
              <span key={s} style={{ color: progress > i * 33 ? "var(--accent-teal)" : undefined }}>{s}</span>
            ))}
          </div>
        </div>
      )}

      {error && (
        <div style={{ fontSize: 12, color: "var(--destructive)", maxWidth: 520 }}>{error}</div>
      )}
    </div>
  );
}

function getStepLabel(step: string) {
  if (step === "uploading") return "Uploading video…";
  if (step === "transcribing") return "Transcribing audio with word-level timestamps…";
  if (step === "analysing") return "Running 6-layer intelligence analysis…";
  if (step === "done") return "Done! Loading studio…";
  return "";
}

async function pollStatus(videoId: string, targetStatus: string, maxRetries: number) {
  for (let i = 0; i < maxRetries; i++) {
    await new Promise((r) => setTimeout(r, 2000));
    const data = await api.get<{ status: string }>(`/api/transcribe/${videoId}/status`);
    if (data.status === targetStatus || data.status === "analysed") return;
    if (data.status === "error") throw new Error("Processing error");
  }
}
