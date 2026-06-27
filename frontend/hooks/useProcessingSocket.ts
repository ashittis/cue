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
    const id = videoId;

    let closedByUs = false;
    let heartbeat: ReturnType<typeof setInterval> | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    function connect() {
      const ws = new WebSocket(`${WS_BASE}/ws/${id}`);
      wsRef.current = ws;

      ws.onopen = () => {
        appendLog("Connected to processing stream.", "info");
        // Heartbeat under the server's 30s idle window so the socket stays open.
        heartbeat = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send("ping");
        }, 20000);
      };

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          // Keepalive frames — don't surface them in the log.
          if (msg.type === "ping" || msg.type === "pong") return;
          const text = msg.message ?? msg.text ?? String(ev.data);
          const level = msg.level ?? "info";
          appendLog(text, level);

          if (msg.progress !== undefined) setProgress(msg.progress);
          if (msg.type === "start") startJob(msg.job ?? "analysing", id);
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
        if (heartbeat) { clearInterval(heartbeat); heartbeat = null; }
        if (closedByUs) return;
        // Unexpected drop (e.g. backend restart) — reconnect with a short delay.
        reconnectTimer = setTimeout(connect, 2000);
      };
    }

    connect();

    return () => {
      closedByUs = true;
      if (heartbeat) clearInterval(heartbeat);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [videoId]);
}
