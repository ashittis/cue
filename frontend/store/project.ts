import { create } from "zustand";
import { ProjectDetail, ProjectVideo, ProjectBible } from "@/types/project";

interface ProjectState {
  project: ProjectDetail | null;
  bible: ProjectBible | null;
  activeVideoId: string | null;
  loading: boolean;
  error: string | null;

  setProject: (project: ProjectDetail, bible: ProjectBible | null) => void;
  setActiveVideo: (id: string) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  getActiveVideo: () => ProjectVideo | null;
  reset: () => void;
}

export const useProjectStore = create<ProjectState>((set, get) => ({
  project: null,
  bible: null,
  activeVideoId: null,
  loading: false,
  error: null,

  setProject: (project, bible) =>
    set((s) => ({
      project,
      bible,
      activeVideoId:
        s.activeVideoId && project.videos.some((v) => v.id === s.activeVideoId)
          ? s.activeVideoId
          : project.videos[0]?.id ?? null,
    })),

  setActiveVideo: (id) => set({ activeVideoId: id }),
  setLoading: (loading) => set({ loading }),
  setError: (error) => set({ error }),

  getActiveVideo: () => {
    const { project, activeVideoId } = get();
    if (!project || !activeVideoId) return null;
    return project.videos.find((v) => v.id === activeVideoId) ?? null;
  },

  reset: () => set({ project: null, bible: null, activeVideoId: null, error: null }),
}));
