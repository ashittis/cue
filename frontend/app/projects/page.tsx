"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ProjectGrid } from "@/components/dashboard/ProjectGrid";
import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { api } from "@/lib/api";
import { ProjectSummary } from "@/types/project";

export default function ProjectsPage() {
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

  return (
    <AppShell>
      <div>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
            Projects
          </h1>
          <button
            onClick={() => setShowCreate(true)}
            style={{
              background: "var(--accent-blue)",
              border: "none",
              borderRadius: 7,
              padding: "8px 18px",
              fontSize: 13,
              fontWeight: 600,
              color: "#fff",
              cursor: "pointer",
            }}
          >
            + New project
          </button>
        </div>
        <ProjectGrid projects={projects} onNew={() => setShowCreate(true)} onDeleted={load} />
      </div>

      <CreateProjectModal
        open={showCreate}
        onClose={() => { setShowCreate(false); load(); }}
      />
    </AppShell>
  );
}
