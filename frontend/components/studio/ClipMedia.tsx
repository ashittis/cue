"use client";
/**
 * Visual aids drawn inside a timeline clip: a thumbnail filmstrip for video items
 * and a peak waveform for audio items. Both fetch from the cached /api/media
 * endpoints and are keyed by source_id, so clips that share a source (e.g. the two
 * halves of a razor split) reuse a single fetch.
 *
 * Filmstrip mapping: the sprite is a horizontal strip covering the whole source
 * (frames × interval seconds). We size the background so the clip's source window
 * [in_point, out_point] fills the clip width, and offset it by in_point — so a
 * trimmed clip shows exactly the frames it now contains.
 */
import { useEffect, useRef, useState } from "react";
import {
  getThumbnails, getWaveform, mediaUrl,
  type FilmstripResponse, type WaveformResponse,
} from "@/lib/api";
import type { EDLItem } from "@/types/project";

// Module-level caches shared across all clip instances (keyed by video:source).
const stripCache = new Map<string, Promise<FilmstripResponse>>();
const waveCache = new Map<string, Promise<WaveformResponse>>();

function key(videoId: string, sourceId: string | null): string {
  return `${videoId}:${sourceId ?? "self"}`;
}

export function ClipFilmstrip({ videoId, item, height }: { videoId: string; item: EDLItem; height: number }) {
  const [strip, setStrip] = useState<FilmstripResponse | null>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    cancelled.current = false;
    const k = key(videoId, item.source_id);
    let p = stripCache.get(k);
    if (!p) {
      p = getThumbnails(videoId, item.source_id);
      stripCache.set(k, p);
    }
    p.then((r) => { if (!cancelled.current) setStrip(r); })
      .catch(() => { stripCache.delete(k); }); // allow retry on failure
    return () => { cancelled.current = true; };
  }, [videoId, item.source_id]);

  if (!strip || !strip.frames) return null;

  const total = strip.frames * strip.interval; // seconds covered by the sprite
  const fracStart = total > 0 ? item.in_point / total : 0;
  const fracWindow = total > 0 ? Math.max(0.0001, (item.out_point - item.in_point) / total) : 1;
  // Scale the whole sprite so its `fracWindow` slice fills 100% of the clip width.
  const sizePct = (1 / fracWindow) * 100;
  const posPct = fracWindow < 1 ? (fracStart / (1 - fracWindow)) * 100 : 0;

  return (
    <div
      aria-hidden
      style={{
        position: "absolute", inset: 0, borderRadius: 3, overflow: "hidden",
        backgroundImage: `url(${mediaUrl(strip.url)})`,
        backgroundRepeat: "no-repeat",
        backgroundSize: `${sizePct}% ${height}px`,
        backgroundPosition: `${posPct}% center`,
        opacity: 0.85,
      }}
    />
  );
}

export function ClipWaveform({ videoId, item, width, height, color }: {
  videoId: string; item: EDLItem; width: number; height: number; color: string;
}) {
  const [wave, setWave] = useState<WaveformResponse | null>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    cancelled.current = false;
    const k = key(videoId, item.source_id);
    let p = waveCache.get(k);
    if (!p) {
      p = getWaveform(videoId, item.source_id);
      waveCache.set(k, p);
    }
    p.then((r) => { if (!cancelled.current) setWave(r); })
      .catch(() => { waveCache.delete(k); });
    return () => { cancelled.current = true; };
  }, [videoId, item.source_id]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !wave || !wave.peaks.length) return;
    const w = Math.max(1, Math.floor(width));
    const h = Math.max(1, Math.floor(height));
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = color;

    const dur = wave.duration || (item.out_point);
    const N = wave.peaks.length;
    const startIdx = dur > 0 ? Math.floor((item.in_point / dur) * N) : 0;
    const endIdx = dur > 0 ? Math.ceil((item.out_point / dur) * N) : N;
    const span = Math.max(1, endIdx - startIdx);
    const mid = h / 2;
    for (let x = 0; x < w; x++) {
      const idx = startIdx + Math.floor((x / w) * span);
      const peak = wave.peaks[Math.min(N - 1, Math.max(0, idx))] ?? 0;
      const bar = Math.max(1, peak * (h - 2));
      ctx.fillRect(x, mid - bar / 2, 1, bar);
    }
  }, [wave, width, height, color, item.in_point, item.out_point]);

  if (!wave || !wave.peaks.length) return null;
  return <canvas ref={canvasRef} aria-hidden style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0.7 }} />;
}
