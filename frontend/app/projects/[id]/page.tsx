"use client";

import { useEffect, useState, use } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { PipelineBadge } from "@/components/shared/PipelineBadge";
import { StatusPill } from "@/components/shared/StatusPill";
import { BiblePanel } from "@/components/bible/BiblePanel";
import { api } from "@/lib/api";
import { ProjectDetail, ProjectBible, ProjectVideo } from "@/types/project";

type Tab = "studio" | "bible" | "export";

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [bible, setBible] = useState<ProjectBible | null>(null);
  const [activeVideo, setActiveVideo] = useState<ProjectVideo | null>(null);
  const [tab, setTab] = useState<Tab>("studio");
  const [loading, setLoading] = useState(true);

  async function load() {
    try {
      const [proj, bib] = await Promise.all([
        api.get<ProjectDetail>(`/api/projects/${id}/detail`),
        api.get<ProjectBible>(`/api/bible/${id}`),
      ]);
      setProject(proj);
      setBible(bib);
      if (!activeVideo && proj.videos.length > 0) {
        setActiveVideo(proj.videos[0]);
      } else if (activeVideo) {
        const updated = proj.videos.find((v) => v.id === activeVideo.id);
        if (updated) setActiveVideo(updated);
      }
    } catch {
      // DB not connected yet — show skeleton
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [id]);

  if (loading) return <LoadingSkeleton />;

  if (!project) return (
    <AppShell>
      <div style={{ padding: 32, color: "var(--text-muted)", fontSize: 13 }}>
        Project not found or API offline.{" "}
        <button onClick={() => router.push("/dashboard")} style={{ color: "var(--accent-blue)", background: "none", border: "none", cursor: "pointer" }}>
          Back to dashboard
        </button>
      </div>
    </AppShell>
  );

  return (
    <AppShell>
      <div style={{ display: "flex", flexDirection: "column", height: "calc(100vh - 56px)" }}>

        {/* Project header */}
        <div style={{
          padding: "0 24px",
          height: 52,
          borderBottom: "1px solid var(--border-subtle)",
          display: "flex",
          alignItems: "center",
          gap: 12,
          flexShrink: 0,
        }}>
          <button
            onClick={() => router.push("/projects")}
            style={{ background: "none", border: "none", cursor: "pointer", color: "var(--text-muted)", fontSize: 13 }}
          >
            ← Projects
          </button>
          <span style={{ color: "var(--border-subtle)" }}>/</span>
          <span style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>{project.name}</span>
          <PipelineBadge type={project.pipeline_type} />
          <StatusPill status={project.status} />

          {/* Tab bar */}
          <div style={{ marginLeft: "auto", display: "flex", gap: 2 }}>
            {(["studio", "bible", "export"] as Tab[]).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                style={{
                  padding: "6px 14px",
                  fontSize: 13,
                  fontWeight: tab === t ? 600 : 400,
                  color: tab === t ? "var(--text-primary)" : "var(--text-muted)",
                  background: tab === t ? "var(--elevated)" : "none",
                  border: tab === t ? "1px solid var(--border-subtle)" : "1px solid transparent",
                  borderRadius: 6,
                  cursor: "pointer",
                  textTransform: "capitalize",
                }}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        {/* Video selector (if multi-video) */}
        {project.videos.length > 1 && (
          <div style={{
            padding: "0 24px",
            height: 40,
            borderBottom: "1px solid var(--border-subtle)",
            display: "flex",
            alignItems: "center",
            gap: 8,
            flexShrink: 0,
            overflowX: "auto",
          }}>
            {project.videos.map((v) => (
              <button
                key={v.id}
                onClick={() => setActiveVideo(v)}
                style={{
                  padding: "3px 12px",
                  fontSize: 12,
                  color: activeVideo?.id === v.id ? "var(--text-primary)" : "var(--text-muted)",
                  background: activeVideo?.id === v.id ? "var(--elevated)" : "none",
                  border: `1px solid ${activeVideo?.id === v.id ? "var(--border-strong)" : "transparent"}`,
                  borderRadius: 5,
                  cursor: "pointer",
                  whiteSpace: "nowrap",
                }}
              >
                {v.title}
              </button>
            ))}
          </div>
        )}

        {/* Tab content */}
        <div style={{ flex: 1, overflow: "hidden" }}>
          {tab === "bible" && bible && (
            <BiblePanel projectId={id} bible={bible} onRefresh={load} />
          )}
          {tab === "bible" && !bible && (
            <div style={{ padding: 32, color: "var(--text-muted)", fontSize: 13 }}>
              Bible not available (API offline).
            </div>
          )}
          {tab === "studio" && activeVideo && project.pipeline_type === "C" && (
            <SequencePanelLazy video={activeVideo} onRefresh={load} />
          )}
          {tab === "studio" && activeVideo && project.pipeline_type !== "C" && (
            <StudioTab video={activeVideo} onRefresh={load} pipelineType={project.pipeline_type} />
          )}
          {tab === "studio" && !activeVideo && (
            <div style={{ padding: 32, color: "var(--text-muted)", fontSize: 13 }}>No videos in this project.</div>
          )}
          {tab === "export" && activeVideo && (
            <ExportTab video={activeVideo} onRefresh={load} />
          )}
          {tab === "export" && !activeVideo && (
            <div style={{ padding: 32, color: "var(--text-muted)", fontSize: 13 }}>No videos to export.</div>
          )}
        </div>
      </div>
    </AppShell>
  );
}

// ── Studio tab (Phase 4+7) ────────────────────────────────────────────────

function StudioTab({ video, onRefresh, pipelineType }: { video: ProjectVideo; onRefresh: () => void; pipelineType: "A" | "B" }) {
  if (!video.source_file_path && pipelineType === "B") {
    return <UploadTabLazy video={video} onDone={onRefresh} />;
  }
  return <StudioEditorLazy video={video} onRefresh={onRefresh} pipelineType={pipelineType} />;
}

function UploadTabLazy({ video, onDone }: { video: ProjectVideo; onDone: () => void }) {
  const [Comp, setComp] = useState<React.ComponentType<{ video: ProjectVideo; onDone: () => void }> | null>(null);
  useEffect(() => {
    import("@/components/studio/UploadPanel").then((m) => setComp(() => m.UploadPanel));
  }, []);
  if (!Comp) return <LoadingPane text="Loading uploader…" />;
  return <Comp video={video} onDone={onDone} />;
}

function StudioEditorLazy({ video, onRefresh, pipelineType }: { video: ProjectVideo; onRefresh: () => void; pipelineType: "A" | "B" }) {
  const [Comp, setComp] = useState<React.ComponentType<{ video: ProjectVideo; onRefresh: () => void; pipelineType?: "A" | "B" }> | null>(null);
  useEffect(() => {
    import("@/components/studio/StudioEditor").then((m) => setComp(() => m.StudioEditor));
  }, []);
  if (!Comp) return <LoadingPane text="Loading studio…" />;
  return <Comp video={video} onRefresh={onRefresh} pipelineType={pipelineType} />;
}

// ── Sequence tab (Pipeline C) ─────────────────────────────────────────────
// Upload long-form → discover + auto-edit clips → review gallery → open any clip
// in the studio editor.
function SequencePanelLazy({ video, onRefresh }: { video: ProjectVideo; onRefresh: () => void }) {
  const [Comp, setComp] = useState<React.ComponentType<{ video: ProjectVideo; onRefresh: () => void }> | null>(null);
  useEffect(() => {
    import("@/components/studio/SequencePanel").then((m) => setComp(() => m.SequencePanel));
  }, []);
  if (!Comp) return <LoadingPane text="Loading sequence…" />;
  return <Comp video={video} onRefresh={onRefresh} />;
}

// ── Export tab (Phase 9) ──────────────────────────────────────────────────

function ExportTab({ video, onRefresh }: { video: ProjectVideo; onRefresh: () => void }) {
  const [Comp, setComp] = useState<React.ComponentType<{ video: ProjectVideo; onRefresh: () => void }> | null>(null);
  useEffect(() => {
    import("@/components/export/ExportPanel").then((m) => setComp(() => m.ExportPanel));
  }, []);
  if (!Comp) return <LoadingPane text="Loading export…" />;
  return <Comp video={video} onRefresh={onRefresh} />;
}

// ── Shared skeletons ──────────────────────────────────────────────────────

function LoadingPane({ text }: { text: string }) {
  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", color: "var(--text-muted)", fontSize: 13 }}>
      {text}
    </div>
  );
}

function LoadingSkeleton() {
  return (
    <AppShell>
      <div style={{ padding: 32, color: "var(--text-muted)", fontSize: 13 }}>Loading project…</div>
    </AppShell>
  );
}
