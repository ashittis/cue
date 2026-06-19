"use client";

import Link from "next/link";
import { useState } from "react";
import { ProjectSummary } from "@/types/project";
import { deleteProject } from "@/lib/api";
import { StatusPill } from "../shared/StatusPill";
import { MonoText } from "../shared/MonoText";
import { Modal } from "../shared/Modal";
import { PlusIcon } from "../layout/icons";

function ProjectCard({ project, onDelete }: { project: ProjectSummary; onDelete: (p: ProjectSummary) => void }) {
  return (
    <Link
      href={`/projects/${project.id}`}
      className="transition-colors"
      style={{
        position: "relative",
        display: "block",
        borderRadius: 8,
        overflow: "hidden",
        background: "var(--surface)",
        border: "1px solid var(--border-subtle)",
        boxShadow: "var(--card-shadow)",
        textDecoration: "none",
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.backgroundColor = "var(--elevated)";
        e.currentTarget.style.borderColor = "var(--border-strong)";
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.backgroundColor = "var(--surface)";
        e.currentTarget.style.borderColor = "var(--border-subtle)";
      }}
    >
      {/* Delete — stop navigation, open confirm */}
      <button
        title="Delete project"
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); onDelete(project); }}
        style={{
          position: "absolute",
          top: 8,
          right: 8,
          zIndex: 2,
          width: 26,
          height: 26,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          borderRadius: 6,
          border: "1px solid var(--border-subtle)",
          background: "rgba(10,10,15,0.7)",
          color: "var(--text-muted)",
          fontSize: 13,
          lineHeight: 1,
          cursor: "pointer",
        }}
        onMouseEnter={(e) => { e.currentTarget.style.color = "var(--destructive)"; e.currentTarget.style.borderColor = "var(--destructive)"; }}
        onMouseLeave={(e) => { e.currentTarget.style.color = "var(--text-muted)"; e.currentTarget.style.borderColor = "var(--border-subtle)"; }}
      >
        🗑
      </button>

      {/* Thumbnail */}
      <div style={{
        width: "100%",
        aspectRatio: "16/9",
        background: "var(--elevated)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
      }}>
        {project.thumbnail_url ? (
          <img src={project.thumbnail_url} alt={project.name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        ) : (
          <span style={{ fontSize: 20, color: "var(--border-strong)", userSelect: "none" }}>▶</span>
        )}
      </div>

      {/* Meta */}
      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 5 }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
          <span style={{ fontSize: 13, fontWeight: 500, color: "var(--text-primary)", lineHeight: 1.3, letterSpacing: "-0.01em" }}>
            {project.name}
          </span>
          <StatusPill status={project.status} />
        </div>
        <MonoText>
          {project.video_count} video{project.video_count !== 1 ? "s" : ""}
        </MonoText>
      </div>
    </Link>
  );
}

function EmptyState({ onNew }: { onNew: () => void }) {
  return (
    <div
      style={{
        gridColumn: "1 / -1",
        display: "flex",
        flexDirection: "row",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "16px 20px",
        borderRadius: 8,
        background: "var(--surface)",
        border: "1px dashed var(--border-subtle)",
        gap: 16,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <div style={{
          width: 28, height: 28, borderRadius: "50%",
          background: "var(--elevated)",
          display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
        }}>
          <PlusIcon size={13} style={{ color: "var(--text-muted)" }} />
        </div>
        <div>
          <p style={{ fontSize: 13, fontWeight: 500, color: "var(--text-primary)", margin: "0 0 2px" }}>
            No projects yet
          </p>
          <p style={{ fontSize: 12, color: "var(--text-muted)", margin: 0 }}>
            Choose a pipeline above to create your first video.
          </p>
        </div>
      </div>
      <button
        onClick={onNew}
        style={{
          flexShrink: 0, background: "var(--accent-blue)", border: "none",
          borderRadius: 6, padding: "6px 14px", fontSize: 12, fontWeight: 500,
          color: "#fff", cursor: "pointer",
        }}
      >
        Create project
      </button>
    </div>
  );
}

export function ProjectGrid({ projects, onNew, onDeleted }: { projects: ProjectSummary[]; onNew: () => void; onDeleted?: () => void }) {
  const [pending, setPending] = useState<ProjectSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  async function confirmDelete() {
    if (!pending) return;
    setDeleting(true);
    setError("");
    try {
      await deleteProject(pending.id);
      setPending(null);
      onDeleted?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 }}>
        <h2 style={{
          fontSize: 10, fontWeight: 600, textTransform: "uppercase",
          letterSpacing: "0.08em", color: "var(--text-muted)", margin: 0,
        }}>
          Recent projects
        </h2>
        {projects.length > 0 && (
          <button
            onClick={onNew}
            style={{
              display: "flex", alignItems: "center", gap: 4,
              background: "none", border: "1px solid var(--border-subtle)",
              borderRadius: 5, padding: "3px 8px", fontSize: 11,
              color: "var(--text-body)", cursor: "pointer",
            }}
          >
            <PlusIcon size={10} style={{ color: "var(--text-body)" }} />
            New project
          </button>
        )}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12 }}>
        {projects.length === 0 ? (
          <EmptyState onNew={onNew} />
        ) : (
          projects.map((p) => <ProjectCard key={p.id} project={p} onDelete={setPending} />)
        )}
      </div>

      <Modal open={!!pending} onClose={() => !deleting && setPending(null)} title="Delete project" width={420}>
        <p style={{ fontSize: 13, color: "var(--text-body)", lineHeight: 1.6, margin: "0 0 8px" }}>
          Permanently delete <strong style={{ color: "var(--text-primary)" }}>{pending?.name}</strong>? This removes
          its videos, brief, and all edits. This can&apos;t be undone.
        </p>
        {error && <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 8 }}>{error}</div>}
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 16 }}>
          <button
            onClick={() => setPending(null)}
            disabled={deleting}
            style={{
              background: "none", border: "1px solid var(--border-subtle)", borderRadius: 6,
              padding: "7px 14px", fontSize: 12, color: "var(--text-muted)", cursor: deleting ? "not-allowed" : "pointer",
            }}
          >
            Cancel
          </button>
          <button
            onClick={confirmDelete}
            disabled={deleting}
            style={{
              background: "var(--destructive)", border: "none", borderRadius: 6,
              padding: "7px 14px", fontSize: 12, fontWeight: 600, color: "#fff",
              cursor: deleting ? "not-allowed" : "pointer", opacity: deleting ? 0.7 : 1,
            }}
          >
            {deleting ? "Deleting…" : "Delete project"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
