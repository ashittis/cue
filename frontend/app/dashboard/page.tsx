"use client";

import { useEffect, useState } from "react";
import { Sparkles, Upload, Film } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { ProjectGrid } from "@/components/dashboard/ProjectGrid";
import { StatsRow } from "@/components/dashboard/StatsRow";
import { HeroBanner } from "@/components/dashboard/HeroBanner";
import { BentoGrid, type BentoItem } from "@/components/ui/bento-grid";

import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { api } from "@/lib/api";
import { ProjectSummary, PipelineType } from "@/types/project";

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
  const [createPipeline, setCreatePipeline] = useState<PipelineType>("B");

  function openCreate(pipeline: PipelineType = "B") {
    setCreatePipeline(pipeline);
    setShowCreate(true);
  }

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

  const pipelineItems: BentoItem[] = [
    {
      title: "Generate from idea",
      meta: "Pipeline A",
      description: "Type a prompt or paste a script — Cue builds the entire video from scratch.",
      icon: <Sparkles className="w-4 h-4 text-violet-400" />,
      status: "AI",
      tags: ["Script", "Storyboard", "Voice"],
      cta: "Start →",
      accent: "139,92,246",
      colSpan: 2,
      hasPersistentHover: true,
      onClick: () => openCreate("A"),
    },
    {
      title: "Upload footage",
      meta: "Pipeline B",
      description: "Upload a raw video or podcast — Cue transcribes, scores, and edits it for you.",
      icon: <Upload className="w-4 h-4 text-emerald-400" />,
      status: "Edit",
      tags: ["Transcribe", "Auto-edit"],
      cta: "Upload →",
      accent: "34,197,94",
      onClick: () => openCreate("B"),
    },
    {
      title: "Sequence to shorts",
      meta: "Pipeline C",
      description: "Drop a long podcast or stream — Cue finds the best moments and cuts each into a short.",
      icon: <Film className="w-4 h-4 text-amber-400" />,
      status: "Clip",
      tags: ["Moments", "Shorts"],
      cta: "Sequence →",
      accent: "245,158,11",
      colSpan: 2,
      onClick: () => openCreate("C"),
    },
  ];

  return (
    <AppShell>
      <div style={{ position: "relative", zIndex: 1, display: "flex", flexDirection: "column", gap: 16 }}>

        {/* Premium gradient hero */}
        <HeroBanner greeting={getGreeting()} dateLabel={getDateLabel()} onNew={() => openCreate()} />

        {/* Stats */}
        <StatsRow projectCount={projects.length} />

        {/* Pipelines — rendered as a bento grid */}
        <div>
          <div style={{ fontSize: 10, fontWeight: 600, textTransform: "uppercase", letterSpacing: "0.08em", color: "var(--text-muted)", marginBottom: 8 }}>
            Start
          </div>
          <BentoGrid items={pipelineItems} />
        </div>

        {/* Recent projects */}
        <ProjectGrid projects={projects} onNew={() => openCreate()} onDeleted={load} />

      </div>

      <CreateProjectModal open={showCreate} onClose={handleModalClose} initialPipeline={createPipeline} />
    </AppShell>
  );
}
