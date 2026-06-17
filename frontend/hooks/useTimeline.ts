"use client";
import { useEffect } from "react";
import { useTimelineStore } from "@/store/timeline";
import { Segment } from "@/types/project";

export function useTimeline(segments: Segment[], duration: number) {
  const store = useTimelineStore();

  useEffect(() => {
    store.setSegments(segments, duration);
  }, [segments, duration]);

  function seekToSegment(id: number) {
    const seg = store.segments.find((s) => s.id === id);
    if (seg) store.setPlayhead(seg.start);
    store.selectSegment(id);
  }

  function seekToTime(t: number) {
    store.setPlayhead(t);
    const seg = store.segments.find((s) => s.start <= t && s.end >= t);
    store.selectSegment(seg?.id ?? null);
  }

  return {
    segments: store.segments,
    duration: store.duration,
    playhead: store.playhead,
    zoom: store.zoom,
    selectedSegmentId: store.selectedSegmentId,
    showSilence: store.showSilence,
    showFillers: store.showFillers,
    showBroll: store.showBroll,
    targetDuration: store.targetDuration,
    seekToSegment,
    seekToTime,
    setZoom: store.setZoom,
    toggleSilence: store.toggleSilence,
    toggleFillers: store.toggleFillers,
    toggleBroll: store.toggleBroll,
    setTargetDuration: store.setTargetDuration,
  };
}
