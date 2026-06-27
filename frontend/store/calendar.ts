"use client";

import { create } from "zustand";
import type { PublishSchedule, PublishableVideo, SocialPlatform } from "@/types/project";
import {
  listSchedules,
  getPublishableVideos,
  createSchedule,
  updateSchedule,
  cancelSchedule,
  publishNow,
} from "@/lib/api";

interface CalendarState {
  schedules: PublishSchedule[];
  publishable: PublishableVideo[];
  loading: boolean;
  error: string | null;

  load: (projectId?: string) => Promise<void>;
  schedule: (input: {
    video_id: string;
    platform: SocialPlatform;
    scheduled_at: string;
    caption?: string | null;
    hashtags?: string | null;
  }) => Promise<void>;
  move: (id: string, scheduledAt: string) => Promise<void>;
  cancel: (id: string) => Promise<void>;
  runNow: (id: string) => Promise<void>;
  // Apply a status flip pushed over the WS publish channel without a full reload.
  applyStatus: (id: string, status: PublishSchedule["status"]) => void;
}

function replace(list: PublishSchedule[], updated: PublishSchedule): PublishSchedule[] {
  return list.map((s) => (s.id === updated.id ? updated : s));
}

export const useCalendarStore = create<CalendarState>((set, get) => ({
  schedules: [],
  publishable: [],
  loading: false,
  error: null,

  load: async (projectId) => {
    set({ loading: true, error: null });
    try {
      const [schedules, publishable] = await Promise.all([
        listSchedules({ projectId }),
        getPublishableVideos(projectId),
      ]);
      set({ schedules, publishable, loading: false });
    } catch (e) {
      set({ loading: false, error: e instanceof Error ? e.message : "Failed to load calendar" });
    }
  },

  schedule: async (input) => {
    const created = await createSchedule(input);
    set({ schedules: [...get().schedules, created] });
  },

  move: async (id, scheduledAt) => {
    const updated = await updateSchedule(id, { scheduled_at: scheduledAt });
    set({ schedules: replace(get().schedules, updated) });
  },

  cancel: async (id) => {
    const updated = await cancelSchedule(id);
    set({ schedules: replace(get().schedules, updated) });
  },

  runNow: async (id) => {
    const updated = await publishNow(id);
    set({ schedules: replace(get().schedules, updated) });
  },

  applyStatus: (id, status) => {
    set({
      schedules: get().schedules.map((s) => (s.id === id ? { ...s, status } : s)),
    });
  },
}));
