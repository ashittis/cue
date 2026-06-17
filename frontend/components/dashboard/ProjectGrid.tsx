"use client";

import Link from "next/link";
import { ProjectSummary } from "@/types/project";
import { StatusPill } from "../shared/StatusPill";
import { MonoText } from "../shared/MonoText";
import { PlusIcon } from "../layout/icons";

function ProjectCard({ project }: { project: ProjectSummary }) {
  return (
    <Link
      href={`/projects/${project.id}`}
      className="transition-colors"
      style={{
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

export function ProjectGrid({ projects, onNew }: { projects: ProjectSummary[]; onNew: () => void }) {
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
          projects.map((p) => <ProjectCard key={p.id} project={p} />)
        )}
      </div>
    </div>
  );
}
