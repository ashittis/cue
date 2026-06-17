import { create } from "zustand";

export type JobType = "idle" | "uploading" | "transcribing" | "analysing" | "generating" | "rendering";

export interface LogLine {
  ts: number;
  text: string;
  level: "info" | "success" | "warning" | "error";
}

interface ProcessingState {
  jobType: JobType;
  progress: number;
  logLines: LogLine[];
  currentVideoId: string | null;

  startJob: (type: JobType, videoId: string) => void;
  setProgress: (progress: number) => void;
  appendLog: (text: string, level?: LogLine["level"]) => void;
  finishJob: () => void;
  failJob: (message: string) => void;
  clearLogs: () => void;
}

export const useProcessingStore = create<ProcessingState>((set) => ({
  jobType: "idle",
  progress: 0,
  logLines: [],
  currentVideoId: null,

  startJob: (jobType, currentVideoId) =>
    set({ jobType, currentVideoId, progress: 0, logLines: [] }),

  setProgress: (progress) => set({ progress: Math.max(0, Math.min(100, progress)) }),

  appendLog: (text, level = "info") =>
    set((s) => ({
      logLines: [...s.logLines, { ts: Date.now(), text, level }].slice(-200),
    })),

  finishJob: () =>
    set((s) => ({
      jobType: "idle",
      progress: 100,
      logLines: [...s.logLines, { ts: Date.now(), text: "Done.", level: "success" }],
    })),

  failJob: (message) =>
    set((s) => ({
      jobType: "idle",
      logLines: [...s.logLines, { ts: Date.now(), text: `Error: ${message}`, level: "error" }],
    })),

  clearLogs: () => set({ logLines: [] }),
}));
