"use client";
import { useEffect, useRef } from "react";
import { useProcessingStore } from "@/store/processing";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
const WS_BASE = API_BASE.replace(/^http/, "ws");

export function useProcessingSocket(videoId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const { startJob, appendLog, setProgress, finishJob, failJob } =
    useProcessingStore();

  useEffect(() => {
    if (!videoId) return;

    const ws = new WebSocket(`${WS_BASE}/ws/${videoId}`);
    wsRef.current = ws;

    ws.onopen = () => {
      appendLog("Connected to processing stream.", "info");
    };

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        const text = msg.message ?? msg.text ?? String(ev.data);
        const level = msg.level ?? "info";
        appendLog(text, level);

        if (msg.progress !== undefined) setProgress(msg.progress);
        if (msg.type === "start") startJob(msg.job ?? "analysing", videoId);
        if (msg.type === "done") finishJob();
        if (msg.type === "error") failJob(text);
      } catch {
        appendLog(String(ev.data), "info");
      }
    };

    ws.onerror = () => {
      appendLog("WebSocket error — check API connection.", "warning");
    };

    ws.onclose = () => {
      appendLog("Processing stream closed.", "info");
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [videoId]);
}
