"use client";

import { useMemo, useState } from "react";
import type { PublishSchedule, PublishableVideo } from "@/types/project";
import { ScheduleChip } from "./ScheduleChip";
import { UnscheduledRail } from "./UnscheduledRail";

type View = "month" | "week";

// What's currently being dragged — a ready video (create) or a chip (reschedule).
type DragPayload = { kind: "video"; id: string } | { kind: "schedule"; id: string };

interface CalendarViewProps {
  schedules: PublishSchedule[];
  publishable: PublishableVideo[];
  loading: boolean;
  onScheduleVideoOnDay: (video: PublishableVideo, day: Date) => void;
  onMoveSchedule: (id: string, day: Date) => void;
  onCancel: (id: string) => void;
  onPublishNow: (id: string) => void;
}

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function ymd(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function startOfWeek(d: Date): Date {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  x.setDate(x.getDate() - x.getDay());
  return x;
}

// 42 cells (6 weeks) covering the month that `cursor` falls in.
function monthGrid(cursor: Date): Date[] {
  const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const start = startOfWeek(first);
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return d;
  });
}

function weekGrid(cursor: Date): Date[] {
  const start = startOfWeek(cursor);
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    return d;
  });
}

export function CalendarView({
  schedules,
  publishable,
  loading,
  onScheduleVideoOnDay,
  onMoveSchedule,
  onCancel,
  onPublishNow,
}: CalendarViewProps) {
  const [view, setView] = useState<View>("month");
  const [cursor, setCursor] = useState(() => new Date());
  const [drag, setDrag] = useState<DragPayload | null>(null);
  const [overKey, setOverKey] = useState<string | null>(null);

  const todayKey = ymd(new Date());
  const days = useMemo(() => (view === "month" ? monthGrid(cursor) : weekGrid(cursor)), [view, cursor]);

  // Group schedules by local day; canceled rows are hidden from the grid.
  const byDay = useMemo(() => {
    const map = new Map<string, PublishSchedule[]>();
    for (const s of schedules) {
      if (s.status === "canceled") continue;
      const key = ymd(new Date(s.scheduled_at));
      (map.get(key) ?? map.set(key, []).get(key)!).push(s);
    }
    for (const list of map.values()) {
      list.sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
    }
    return map;
  }, [schedules]);

  const videoById = useMemo(
    () => new Map(publishable.map((v) => [v.id, v])),
    [publishable],
  );

  function shift(dir: number) {
    const next = new Date(cursor);
    if (view === "month") next.setMonth(next.getMonth() + dir);
    else next.setDate(next.getDate() + dir * 7);
    setCursor(next);
  }

  function drop(day: Date) {
    setOverKey(null);
    if (!drag) return;
    if (drag.kind === "video") {
      const v = videoById.get(drag.id);
      if (v) onScheduleVideoOnDay(v, day);
    } else {
      onMoveSchedule(drag.id, day);
    }
    setDrag(null);
  }

  const title =
    view === "month"
      ? cursor.toLocaleDateString([], { month: "long", year: "numeric" })
      : `Week of ${weekGrid(cursor)[0].toLocaleDateString([], { month: "short", day: "numeric" })}`;

  return (
    <div style={{ display: "flex", gap: 20, alignItems: "flex-start" }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        {/* Header controls */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button onClick={() => shift(-1)} style={navBtn}>‹</button>
            <button onClick={() => setCursor(new Date())} style={{ ...navBtn, width: "auto", padding: "0 10px", fontSize: 12 }}>
              Today
            </button>
            <button onClick={() => shift(1)} style={navBtn}>›</button>
            <span style={{ fontSize: 15, fontWeight: 600, color: "var(--text-primary)", marginLeft: 6 }}>{title}</span>
            {loading && <span style={{ fontSize: 11, color: "var(--text-muted)" }}>loading…</span>}
          </div>
          <div style={{ display: "flex", gap: 4, background: "var(--surface)", border: "1px solid var(--border-subtle)", borderRadius: 6, padding: 2 }}>
            {(["month", "week"] as View[]).map((v) => (
              <button
                key={v}
                onClick={() => setView(v)}
                style={{
                  padding: "5px 12px", fontSize: 12, borderRadius: 4, cursor: "pointer", textTransform: "capitalize",
                  background: view === v ? "var(--elevated)" : "transparent",
                  border: "none",
                  color: view === v ? "var(--text-primary)" : "var(--text-muted)",
                  fontWeight: view === v ? 600 : 400,
                }}
              >
                {v}
              </button>
            ))}
          </div>
        </div>

        {/* Weekday header */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 6, marginBottom: 6 }}>
          {WEEKDAYS.map((w) => (
            <div key={w} style={{ fontSize: 11, fontWeight: 600, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.04em", paddingLeft: 4 }}>
              {w}
            </div>
          ))}
        </div>

        {/* Day grid */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 6 }}>
          {days.map((day) => {
            const key = ymd(day);
            const inMonth = view === "week" || day.getMonth() === cursor.getMonth();
            const isToday = key === todayKey;
            const items = byDay.get(key) ?? [];
            return (
              <div
                key={key}
                onDragOver={(e) => { e.preventDefault(); setOverKey(key); }}
                onDragLeave={() => setOverKey((k) => (k === key ? null : k))}
                onDrop={() => drop(day)}
                style={{
                  minHeight: view === "month" ? 104 : 220,
                  background: inMonth ? "var(--surface)" : "transparent",
                  border: `1px solid ${overKey === key ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                  borderRadius: 8,
                  padding: 6,
                  opacity: inMonth ? 1 : 0.4,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: isToday ? 700 : 500,
                      color: isToday ? "#fff" : "var(--text-muted)",
                      background: isToday ? "var(--accent-violet)" : "transparent",
                      borderRadius: 10,
                      minWidth: 18,
                      height: 18,
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      padding: "0 5px",
                    }}
                  >
                    {day.getDate()}
                  </span>
                </div>
                {items.map((s) => (
                  <ScheduleChip
                    key={s.id}
                    schedule={s}
                    onCancel={onCancel}
                    onPublishNow={onPublishNow}
                    onDragStart={(id) => setDrag({ kind: "schedule", id })}
                  />
                ))}
              </div>
            );
          })}
        </div>
      </div>

      <UnscheduledRail
        videos={publishable}
        onDragStart={(id) => setDrag({ kind: "video", id })}
        onPick={(v) => onScheduleVideoOnDay(v, new Date())}
      />
    </div>
  );
}

const navBtn: React.CSSProperties = {
  width: 28,
  height: 28,
  borderRadius: 6,
  cursor: "pointer",
  background: "var(--surface)",
  border: "1px solid var(--border-subtle)",
  color: "var(--text-primary)",
  fontSize: 16,
  lineHeight: 1,
  display: "inline-flex",
  alignItems: "center",
  justifyContent: "center",
};
