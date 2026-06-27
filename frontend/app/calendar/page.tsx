"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { CalendarView } from "@/components/calendar/CalendarView";
import { ScheduleModal } from "@/components/calendar/ScheduleModal";
import { useCalendarStore } from "@/store/calendar";
import type { PublishableVideo, SocialPlatform } from "@/types/project";

export default function CalendarPage() {
  const { schedules, publishable, loading, error, load, schedule, move, cancel, runNow } = useCalendarStore();

  const [modalOpen, setModalOpen] = useState(false);
  const [modalVideo, setModalVideo] = useState<PublishableVideo | null>(null);
  const [modalDay, setModalDay] = useState<Date | null>(null);

  useEffect(() => {
    load();
    // Poll so chips reflect the scheduler publishing due items in the background.
    const id = setInterval(() => load(), 15000);
    return () => clearInterval(id);
  }, [load]);

  function openSchedule(video: PublishableVideo, day: Date) {
    setModalVideo(video);
    setModalDay(day);
    setModalOpen(true);
  }

  // Header "+ Schedule post" — no locked video; the modal shows a picker.
  function openScheduleBlank() {
    setModalVideo(null);
    setModalDay(new Date());
    setModalOpen(true);
  }

  async function submit(input: {
    video_id: string;
    platform: SocialPlatform;
    scheduled_at: string;
    caption?: string | null;
    hashtags?: string | null;
  }) {
    await schedule(input);
  }

  return (
    <AppShell>
      <div style={{ marginBottom: 20, display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 16 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: "0 0 4px" }}>
            Intelligence Calendar
          </h1>
          <p style={{ fontSize: 13, color: "var(--text-muted)", margin: 0 }}>
            Schedule rendered videos to publish automatically. Drag a video onto a day, or use Schedule post.
          </p>
        </div>
        <button
          onClick={openScheduleBlank}
          className="transition-opacity"
          style={{
            flexShrink: 0, height: 34, padding: "0 16px", borderRadius: 8,
            fontSize: 13, fontWeight: 600, color: "#fff", background: "var(--accent-blue)",
            border: "none", cursor: "pointer",
          }}
          onMouseEnter={(e) => { e.currentTarget.style.opacity = "0.9"; }}
          onMouseLeave={(e) => { e.currentTarget.style.opacity = "1"; }}
        >
          + Schedule post
        </button>
      </div>

      {error && (
        <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 12 }}>{error}</div>
      )}

      <CalendarView
        schedules={schedules}
        publishable={publishable}
        loading={loading}
        onScheduleVideoOnDay={openSchedule}
        onMoveSchedule={(id, day) => {
          // Preserve the existing time-of-day; only move the calendar date.
          const existing = schedules.find((s) => s.id === id);
          const when = existing ? new Date(existing.scheduled_at) : new Date(day);
          const next = new Date(day);
          next.setHours(when.getHours(), when.getMinutes(), 0, 0);
          move(id, next.toISOString());
        }}
        onCancel={cancel}
        onPublishNow={runNow}
      />

      <ScheduleModal
        open={modalOpen}
        video={modalVideo}
        videos={publishable}
        defaultDate={modalDay}
        onClose={() => setModalOpen(false)}
        onSubmit={submit}
      />
    </AppShell>
  );
}
