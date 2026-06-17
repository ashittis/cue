import { create } from "zustand";
import { Segment } from "@/types/project";

interface TimelineState {
  segments: Segment[];
  duration: number;
  playhead: number;
  zoom: number;
  selectedSegmentId: number | null;
  showSilence: boolean;
  showFillers: boolean;
  showBroll: boolean;
  targetDuration: number | null;

  setSegments: (segments: Segment[], duration: number) => void;
  setPlayhead: (t: number) => void;
  setZoom: (z: number) => void;
  selectSegment: (id: number | null) => void;
  toggleSilence: () => void;
  toggleFillers: () => void;
  toggleBroll: () => void;
  setTargetDuration: (d: number | null) => void;
}

export const useTimelineStore = create<TimelineState>((set) => ({
  segments: [],
  duration: 60,
  playhead: 0,
  zoom: 1,
  selectedSegmentId: null,
  showSilence: true,
  showFillers: true,
  showBroll: true,
  targetDuration: null,

  setSegments: (segments, duration) => set({ segments, duration }),
  setPlayhead: (playhead) => set({ playhead }),
  setZoom: (zoom) => set({ zoom: Math.max(0.5, Math.min(zoom, 8)) }),
  selectSegment: (selectedSegmentId) => set({ selectedSegmentId }),
  toggleSilence: () => set((s) => ({ showSilence: !s.showSilence })),
  toggleFillers: () => set((s) => ({ showFillers: !s.showFillers })),
  toggleBroll: () => set((s) => ({ showBroll: !s.showBroll })),
  setTargetDuration: (targetDuration) => set({ targetDuration }),
}));
