"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Modal } from "@/components/shared/Modal";
import { api } from "@/lib/api";
import { PipelineType } from "@/types/project";

interface Props {
  open: boolean;
  onClose: () => void;
}

const PIPELINE_OPTIONS = [
  {
    type: "A" as PipelineType,
    label: "Pipeline A",
    sub: "Script → Video",
    desc: "Start with an idea or script. AI generates the full video.",
    color: "var(--accent-violet)",
  },
  {
    type: "B" as PipelineType,
    label: "Pipeline B",
    sub: "Footage → Reel",
    desc: "Upload raw footage. AI edits it into a polished reel.",
    color: "var(--accent-teal)",
  },
];

export function CreateProjectModal({ open, onClose }: Props) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [pipeline, setPipeline] = useState<PipelineType>("B");
  const [videoCount, setVideoCount] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleCreate() {
    if (!name.trim()) {
      setError("Project name is required");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const project = await api.post<{ id: string }>("/api/projects", {
        name: name.trim(),
        pipeline_type: pipeline,
        video_count: videoCount,
      });
      onClose();
      setName("");
      router.push(`/projects/${project.id}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to create project");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="New Project">
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>

        {/* Pipeline selector */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          {PIPELINE_OPTIONS.map((opt) => (
            <button
              key={opt.type}
              onClick={() => setPipeline(opt.type)}
              style={{
                background: pipeline === opt.type ? `${opt.color}18` : "var(--elevated)",
                border: `1px solid ${pipeline === opt.type ? opt.color : "var(--border-subtle)"}`,
                borderRadius: 8,
                padding: "12px",
                cursor: "pointer",
                textAlign: "left",
                transition: "all 0.15s",
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 600, color: opt.color, marginBottom: 2 }}>
                {opt.label}
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>{opt.sub}</div>
              <div style={{ fontSize: 11, color: "var(--text-body)", lineHeight: 1.4 }}>{opt.desc}</div>
            </button>
          ))}
        </div>

        {/* Name */}
        <div>
          <label style={{ display: "block", fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
            Project name
          </label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleCreate()}
            placeholder="e.g. Jewellery Brand Campaign Q3"
            style={{
              width: "100%",
              background: "var(--elevated)",
              border: "1px solid var(--border-subtle)",
              borderRadius: 6,
              padding: "8px 10px",
              color: "var(--text-primary)",
              fontSize: 14,
              outline: "none",
              boxSizing: "border-box",
            }}
          />
        </div>

        {/* Video count */}
        <div>
          <label style={{ display: "block", fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
            Number of videos
          </label>
          <div style={{ display: "flex", gap: 6 }}>
            {[1, 3, 5, 10].map((n) => (
              <button
                key={n}
                onClick={() => setVideoCount(n)}
                style={{
                  background: videoCount === n ? "var(--accent-blue)" : "var(--elevated)",
                  border: `1px solid ${videoCount === n ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                  borderRadius: 6,
                  padding: "6px 14px",
                  fontSize: 13,
                  color: videoCount === n ? "#fff" : "var(--text-body)",
                  cursor: "pointer",
                }}
              >
                {n}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div style={{ fontSize: 12, color: "var(--destructive)" }}>{error}</div>
        )}

        <button
          onClick={handleCreate}
          disabled={loading}
          style={{
            background: "var(--accent-blue)",
            border: "none",
            borderRadius: 6,
            padding: "10px",
            fontSize: 14,
            fontWeight: 600,
            color: "#fff",
            cursor: loading ? "not-allowed" : "pointer",
            opacity: loading ? 0.7 : 1,
          }}
        >
          {loading ? "Creating…" : "Create Project"}
        </button>
      </div>
    </Modal>
  );
}
