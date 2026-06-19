"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { PipelineCards } from "@/components/dashboard/PipelineCards";
import { ProjectGrid } from "@/components/dashboard/ProjectGrid";
import { StatsRow } from "@/components/dashboard/StatsRow";

import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { api } from "@/lib/api";
import { ProjectSummary } from "@/types/project";

function getGreeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

function getDateLabel() {
  return new Date().toLocaleDateString("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

export default function DashboardPage() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [showCreate, setShowCreate] = useState(false);

  async function load() {
    try {
      const data = await api.get<ProjectSummary[]>("/api/projects");
      setProjects(data);
    } catch {
      setProjects([]);
    }
  }

  useEffect(() => { load(); }, []);

  function handleModalClose() {
    setShowCreate(false);
    load();
  }

  return (
    <AppShell>
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>

        {/* Header — solid dark, no competing gradient */}
        <div
          style={{
            borderRadius: 8,
            padding: "20px 24px",
            background: "var(--surface)",
            border: "1px solid var(--border-subtle)",
            boxShadow: "var(--card-shadow)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div>
            <p style={{ fontSize: 11, color: "var(--text-muted)", margin: "0 0 4px", fontWeight: 500, letterSpacing: "0.02em" }}>
              {getDateLabel()}
            </p>
            <h1 style={{ fontSize: 20, fontWeight: 600, color: "var(--text-primary)", margin: 0, letterSpacing: "-0.02em" }}>
              {getGreeting()}
            </h1>
          </div>

          <button
            onClick={() => setShowCreate(true)}
            className="transition-colors"
            style={{
              height: 30, padding: "0 12px", borderRadius: 6,
              fontSize: 12, fontWeight: 500,
              color: "#fff", background: "var(--accent-blue)",
              border: "none", cursor: "pointer",
            }}
            onMouseEnter={(e) => { e.currentTarget.style.opacity = "0.88"; }}
            onMouseLeave={(e) => { e.currentTarget.style.opacity = "1"; }}
          >
            + New Project
          </button>
        </div>

        {/* Stats */}
        <StatsRow projectCount={projects.length} />

        {/* Pipelines */}
        <div>
          <div style={{ fontSize: 10, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--text-muted)", marginBottom: 8 }}>
            Start
          </div>
          <PipelineCards onNew={() => setShowCreate(true)} />
        </div>

        {/* Recent projects */}
        <ProjectGrid projects={projects} onNew={() => setShowCreate(true)} onDeleted={load} />

      </div>

      <CreateProjectModal open={showCreate} onClose={handleModalClose} />
    </AppShell>
  );
}
