"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Sparkles, Upload, Film, Trash2 } from "lucide-react";
import { ProjectSummary, PipelineType } from "@/types/project";
import { deleteProject } from "@/lib/api";
import { StatusPill } from "../shared/StatusPill";
import { Modal } from "../shared/Modal";
import { PlusIcon } from "../layout/icons";
import { PremiumCard } from "@/components/ui/premium-card";

// Deterministic accent per project so the grid has color without being noisy.
const CARD_ACCENTS = ["139,92,246", "79,124,255", "34,197,94", "245,158,11", "236,72,153", "34,211,238"];
function accentFor(id: string) {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return CARD_ACCENTS[h % CARD_ACCENTS.length];
}

const PIPELINE_META: Record<PipelineType, { Icon: typeof Film; label: string }> = {
  A: { Icon: Sparkles, label: "Script → Video" },
  B: { Icon: Upload, label: "Footage → Reel" },
  C: { Icon: Film, label: "Sequence → Shorts" },
};

function ProjectCard({ project, onDelete }: { project: ProjectSummary; onDelete: (p: ProjectSummary) => void }) {
  const router = useRouter();
  const rgb = accentFor(project.id);
  const { Icon, label } = PIPELINE_META[project.pipeline_type] ?? PIPELINE_META.A;

  return (
    <PremiumCard accent={rgb} onClick={() => router.push(`/projects/${project.id}`)}>
      <div style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
        {/* Header — icon badge + status / delete */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{
            width: 34, height: 34, borderRadius: 9,
            display: "flex", alignItems: "center", justifyContent: "center",
            background: `rgba(${rgb},0.15)`, border: `1px solid rgba(${rgb},0.32)`,
          }}>
            <Icon className="w-4 h-4" style={{ color: `rgb(${rgb})` }} />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <StatusPill status={project.status} />
            <button
              title="Delete project"
              onClick={(e) => { e.stopPropagation(); onDelete(project); }}
              className="opacity-0 group-hover:opacity-100 transition-opacity"
              style={{
                width: 26, height: 26, display: "flex", alignItems: "center", justifyContent: "center",
                borderRadius: 6, border: "1px solid var(--border-subtle)", background: "var(--elevated)",
                color: "var(--text-muted)", cursor: "pointer",
              }}
              onMouseEnter={(e) => { e.currentTarget.style.color = "var(--destructive)"; e.currentTarget.style.borderColor = "var(--destructive)"; }}
              onMouseLeave={(e) => { e.currentTarget.style.color = "var(--text-muted)"; e.currentTarget.style.borderColor = "var(--border-subtle)"; }}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Title + meta */}
        <div>
          <h3 style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", margin: 0, letterSpacing: "-0.01em" }}>
            {project.name}
            <span style={{ marginLeft: 8, fontSize: 12, fontWeight: 400, color: "var(--text-muted)" }}>
              {project.video_count} video{project.video_count !== 1 ? "s" : ""}
            </span>
          </h3>
          <p style={{ fontSize: 12, color: "var(--text-muted)", margin: "4px 0 0" }}>{label}</p>
        </div>

        {/* Tags + hover cta */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <span style={{
            fontSize: 11, padding: "2px 8px", borderRadius: 6,
            background: `rgba(${rgb},0.12)`, color: `rgb(${rgb})`, fontWeight: 500,
          }}>
            Pipeline {project.pipeline_type}
          </span>
          <span className="opacity-0 group-hover:opacity-100 transition-opacity" style={{ fontSize: 11, color: "var(--text-muted)" }}>
            Open →
          </span>
        </div>
      </div>
    </PremiumCard>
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
