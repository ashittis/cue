"use client";
import { useRef, useState, DragEvent } from "react";
import type { ProjectVideo, SequenceClip } from "@/types/project";
import { uploadFile, startDiscovery } from "@/lib/api";
import { FilmIcon } from "@/components/layout/icons";
import { ClipGallery } from "./ClipGallery";
import { StudioEditor } from "./StudioEditor";

const ACCENT = "#F59E0B";

interface Props {
  video: ProjectVideo;     // the project's single source video (long-form)
  onRefresh: () => void;
}

/**
 * Pipeline C host: upload the long-form source → discover + auto-edit clips → review
 * the gallery → open any clip in the full studio editor. A discovered clip is a child
 * ProjectVideo sharing this source's file, so the existing EDL editor edits it directly.
 */
export function SequencePanel({ video, onRefresh }: Props) {
  const [editing, setEditing] = useState<SequenceClip | null>(null);
  const [justUploaded, setJustUploaded] = useState(false);

  // No source yet → upload it first.
  if (!video.source_file_path) {
    return <SourceUploader video={video} onUploaded={() => { setJustUploaded(true); onRefresh(); }} />;
  }

  // Editing a single clip in the full studio (clip = child ProjectVideo sharing the file).
  if (editing) {
    const clipVideo: ProjectVideo = {
      id: editing.id,
      project_id: video.project_id,
      title: editing.title,
      position: 0,
      status: editing.status,
      source_file_path: video.source_file_path,
      preview_url: editing.preview_url,
      transcript: video.transcript,
      segments: null,
      render_spec: null,
    };
    return (
      <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
        <div style={{
          height: 38, flexShrink: 0, display: "flex", alignItems: "center", gap: 10,
          padding: "0 16px", borderBottom: "1px solid var(--border-subtle)",
        }}>
          <button onClick={() => setEditing(null)} style={{
            background: "none", border: "none", cursor: "pointer", color: "var(--text-muted)", fontSize: 13,
          }}>
            ← All clips
          </button>
          <span style={{ color: "var(--border-subtle)" }}>/</span>
          <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>{editing.title}</span>
        </div>
        <div style={{ flex: 1, overflow: "hidden" }}>
          <StudioEditor video={clipVideo} onRefresh={onRefresh} pipelineType="B" />
        </div>
      </div>
    );
  }

  return <ClipGallery source={video} onOpenClip={setEditing} autoStart={justUploaded} />;
}

// ── Minimal single-file uploader (one long-form source) ───────────────────────

function SourceUploader({ video, onUploaded }: { video: ProjectVideo; onUploaded: () => void }) {
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  async function handle(file: File) {
    setBusy(true);
    setError("");
    try {
      await uploadFile(`/api/upload/${video.id}/source`, file);
      // Kick discovery immediately — it transcribes, analyses, and auto-edits clips.
      await startDiscovery(video.id);
      onUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files?.[0];
    if (f) handle(f);
  }

  return (
    <div style={{ padding: "48px 32px", display: "flex", flexDirection: "column", alignItems: "center", gap: 20 }}>
      <div style={{ textAlign: "center", maxWidth: 520 }}>
        <div style={{ fontSize: 16, fontWeight: 700, color: "var(--text-primary)", marginBottom: 4 }}>
          Upload your long-form video
        </div>
        <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
          A podcast, interview, webinar, or stream. Cue finds the best moments and auto-edits each into a short.
        </div>
      </div>

      <div
        onDragEnter={(e) => { e.preventDefault(); setDragging(true); }}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => !busy && fileRef.current?.click()}
        style={{
          width: "100%", maxWidth: 520,
          border: `2px dashed ${dragging ? ACCENT : "var(--border-strong)"}`,
          borderRadius: 12, padding: "48px 32px",
          display: "flex", flexDirection: "column", alignItems: "center", gap: 12,
          cursor: busy ? "default" : "pointer",
          background: dragging ? `rgba(245,158,11,0.05)` : "var(--surface)",
        }}
      >
        <div style={{
          width: 48, height: 48, borderRadius: 12, background: `rgba(245,158,11,0.12)`,
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>
          <FilmIcon size={22} style={{ color: ACCENT }} />
        </div>
        <div style={{ textAlign: "center" }}>
          <div style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", marginBottom: 4 }}>
            {busy ? "Uploading…" : "Drop your video here"}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {busy ? "Then Cue starts discovering clips automatically." : "MP4, MOV, AVI, WebM · up to 2 GB"}
          </div>
        </div>
        {!busy && (
          <span style={{ fontSize: 12, color: ACCENT, border: `1px solid ${ACCENT}`, borderRadius: 6, padding: "4px 14px" }}>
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
          const f = e.target.files?.[0];
          if (f) handle(f);
        }}
      />

      {error && <div style={{ fontSize: 12, color: "var(--destructive)" }}>{error}</div>}
    </div>
  );
}
