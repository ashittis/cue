import { create } from "zustand";
import type { EDL, EDLSuggestion } from "@/types/project";
import { getEDL, autosaveEDL, putEDL, rebuildEDL, startProxyRender, generateSuggestion, getSuggestions } from "@/lib/api";
import { approveSuggestion as opsApprove, rejectSuggestion as opsReject } from "@/lib/edl/ops";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
const WS_BASE = API_BASE.replace(/^http/, "ws");

const AUTOSAVE_MS = 1200;
const PROXY_MS = 1500;
const HISTORY_CAP = 50;

type Tool = "select" | "razor";

interface EdlState {
  videoId: string | null;
  edl: EDL | null;
  origin: "auto" | "edited" | null;
  loading: boolean;

  // editing UI
  selectedItemId: string | null;
  selectedTransitionId: string | null;
  selectedSuggestionId: string | null;
  selectedOverlayId: string | null;
  tool: Tool;
  snap: boolean;
  zoom: number;

  // suggestions (opt-in AI enhancements)
  previews: Record<string, string>; // `${segment_index}-${opportunity_index}` → generated_url
  generatingSuggestionId: string | null;
  brollProgress: { done: number; total: number } | null; // auto-generate batch progress

  // region selection (for "Analyse selection")
  selStart: number | null;
  selEnd: number | null;

  // playback
  playhead: number;
  playing: boolean;

  // preview proxy
  proxyUrl: string | null;
  proxyVersion: number;
  proxyRendering: boolean;

  // history
  past: EDL[];
  future: EDL[];
  dirty: boolean;

  load: (videoId: string) => Promise<void>;
  commit: (mutator: (edl: EDL) => EDL) => void;
  undo: () => void;
  redo: () => void;
  save: () => Promise<void>;
  revertToAuto: () => Promise<void>;

  selectItem: (id: string | null) => void;
  selectTransition: (id: string | null) => void;
  selectSuggestion: (id: string | null) => void;
  selectOverlay: (id: string | null) => void;
  setTool: (t: Tool) => void;
  toggleSnap: () => void;
  setZoom: (z: number) => void;
  setPlayhead: (t: number) => void;
  setPlaying: (p: boolean) => void;

  // suggestions
  generateForSuggestion: (sug: EDLSuggestion, overridePrompt?: string | null) => Promise<void>;
  approveSuggestion: (sugId: string, url: string) => void;
  rejectSuggestion: (sugId: string) => void;
  refreshSuggestions: () => Promise<void>;
  setSelection: (start: number | null, end: number | null) => void;

  reset: () => void;
}

// Module-level side-effect handles (a store is a singleton).
let ws: WebSocket | null = null;
let autosaveTimer: ReturnType<typeof setTimeout> | null = null;
let proxyTimer: ReturnType<typeof setTimeout> | null = null;

export const useEdlStore = create<EdlState>((set, get) => {
  function scheduleAutosave() {
    if (autosaveTimer) clearTimeout(autosaveTimer);
    autosaveTimer = setTimeout(async () => {
      const { videoId, edl } = get();
      if (!videoId || !edl) return;
      try {
        await autosaveEDL(videoId, edl);
        set({ dirty: false });
      } catch {
        /* non-fatal; next edit retries */
      }
    }, AUTOSAVE_MS);
  }

  function scheduleProxy() {
    if (proxyTimer) clearTimeout(proxyTimer);
    proxyTimer = setTimeout(async () => {
      const { videoId } = get();
      if (!videoId) return;
      try {
        set({ proxyRendering: true });
        await startProxyRender(videoId); // result arrives over WS (proxy_ready)
      } catch {
        set({ proxyRendering: false });
      }
    }, PROXY_MS);
  }

  function openSocket(videoId: string) {
    if (ws) {
      try { ws.close(); } catch { /* ignore */ }
      ws = null;
    }
    try {
      ws = new WebSocket(`${WS_BASE}/ws/${videoId}`);
      ws.onmessage = (ev) => {
        let msg: {
          type?: string; version?: number; proxy_url?: string;
          segment_index?: number; opportunity_index?: number; generated_url?: string;
          done?: number; total?: number;
        };
        try { msg = JSON.parse(ev.data); } catch { return; }
        if (msg.type === "proxy_ready" && msg.proxy_url) {
          // Version guard: ignore a proxy older than the latest we've accepted.
          if ((msg.version ?? 0) >= get().proxyVersion) {
            set({ proxyUrl: msg.proxy_url, proxyVersion: msg.version ?? 0, proxyRendering: false });
          }
        } else if (msg.type === "proxy_error") {
          set({ proxyRendering: false });
        } else if (msg.type === "broll_ready" && msg.generated_url != null) {
          // A suggestion's preview finished — surface it and mark the marker ready.
          const key = `${msg.segment_index}-${msg.opportunity_index}`;
          const { edl, previews, generatingSuggestionId } = get();
          const nextPreviews = { ...previews, [key]: msg.generated_url };
          let nextEdl = edl;
          let clearGen = generatingSuggestionId;
          if (edl) {
            const sugs = edl.suggestions.map((s) => {
              if (s.segment_id === msg.segment_index && s.opportunity_index === msg.opportunity_index) {
                if (s.id === generatingSuggestionId) clearGen = null;
                return s.status === "proposed" ? { ...s, status: "ready" as const } : s;
              }
              return s;
            });
            nextEdl = { ...edl, suggestions: sugs };
          }
          set({ previews: nextPreviews, edl: nextEdl, generatingSuggestionId: clearGen });
        } else if (msg.type === "broll_progress") {
          // Auto-generation batch ran by analysis — show a live count; clear when done.
          const total = msg.total ?? 0;
          const done = msg.done ?? 0;
          set({ brollProgress: total > 0 && done < total ? { done, total } : null });
        } else if (msg.type === "suggestions_updated") {
          void get().refreshSuggestions();
        }
      };
      ws.onclose = () => { ws = null; };
    } catch {
      /* WS optional — preview still works on full render */
    }
  }

  return {
    videoId: null,
    edl: null,
    origin: null,
    loading: false,
    selectedItemId: null,
    selectedTransitionId: null,
    selectedSuggestionId: null,
    selectedOverlayId: null,
    tool: "select",
    snap: true,
    zoom: 1,
    previews: {},
    generatingSuggestionId: null,
    brollProgress: null,
    selStart: null,
    selEnd: null,
    playhead: 0,
    playing: false,
    proxyUrl: null,
    proxyVersion: 0,
    proxyRendering: false,
    past: [],
    future: [],
    dirty: false,

    load: async (videoId) => {
      set({ loading: true, videoId });
      try {
        const res = await getEDL(videoId);
        set({
          edl: res.edl,
          origin: res.origin,
          proxyUrl: res.proxy_url ?? null,
          proxyVersion: res.version ?? 0,
          past: [],
          future: [],
          dirty: false,
          selectedItemId: null,
          selectedTransitionId: null,
          selectedSuggestionId: null,
          selectedOverlayId: null,
          previews: {},
          generatingSuggestionId: null,
          selStart: null,
          selEnd: null,
          playhead: 0,
          playing: false,
          loading: false,
        });
        openSocket(videoId);
      } catch {
        set({ loading: false });
      }
    },

    commit: (mutator) => {
      const { edl, past } = get();
      if (!edl) return;
      const nextEdl = mutator(edl);
      if (nextEdl === edl) return; // no-op mutation
      nextEdl.revision = (edl.revision ?? 0) + 1;
      nextEdl.origin = "edited";
      const nextPast = [...past, edl].slice(-HISTORY_CAP);
      set({ edl: nextEdl, past: nextPast, future: [], origin: "edited", dirty: true });
      scheduleAutosave();
      scheduleProxy();
    },

    undo: () => {
      const { past, future, edl } = get();
      if (!past.length || !edl) return;
      const prev = past[past.length - 1];
      set({ edl: prev, past: past.slice(0, -1), future: [edl, ...future], dirty: true });
      scheduleAutosave();
      scheduleProxy();
    },

    redo: () => {
      const { past, future, edl } = get();
      if (!future.length || !edl) return;
      const nextEdl = future[0];
      set({ edl: nextEdl, past: [...past, edl], future: future.slice(1), dirty: true });
      scheduleAutosave();
      scheduleProxy();
    },

    save: async () => {
      const { videoId, edl } = get();
      if (!videoId || !edl) return;
      const res = await putEDL(videoId, edl);
      set({ dirty: false, origin: "edited", edl: { ...edl, revision: res.version } });
    },

    revertToAuto: async () => {
      const { videoId } = get();
      if (!videoId) return;
      const res = await rebuildEDL(videoId, true);
      if (res.edl) {
        set({
          edl: res.edl,
          origin: "auto",
          past: [],
          future: [],
          dirty: false,
          selectedItemId: null,
          selectedTransitionId: null,
        });
        scheduleProxy();
      }
    },

    selectItem: (id) => set({ selectedItemId: id, selectedTransitionId: null, selectedSuggestionId: null, selectedOverlayId: null }),
    selectTransition: (id) => set({ selectedTransitionId: id, selectedItemId: null, selectedSuggestionId: null, selectedOverlayId: null }),
    selectSuggestion: (id) => set({ selectedSuggestionId: id, selectedItemId: null, selectedTransitionId: null, selectedOverlayId: null }),
    selectOverlay: (id) => set({ selectedOverlayId: id, selectedItemId: null, selectedTransitionId: null, selectedSuggestionId: null }),
    setTool: (tool) => set({ tool }),
    toggleSnap: () => set((s) => ({ snap: !s.snap })),
    setZoom: (z) => set({ zoom: Math.max(0.5, Math.min(z, 12)) }),
    setPlayhead: (playhead) => set({ playhead }),
    setPlaying: (playing) => set({ playing }),
    setSelection: (selStart, selEnd) => set({ selStart, selEnd }),

    // ── Suggestions ─────────────────────────────────────────────────────────
    generateForSuggestion: async (sug, overridePrompt = null) => {
      const { videoId } = get();
      if (!videoId || sug.segment_id == null) return;
      set({ generatingSuggestionId: sug.id });
      try {
        // Preview arrives over WS (broll_ready) → updates previews + status.
        await generateSuggestion(videoId, sug.segment_id, sug.opportunity_index, overridePrompt);
      } catch {
        set({ generatingSuggestionId: null });
      }
    },

    approveSuggestion: (sugId, url) => {
      get().commit((cur) => opsApprove(cur, sugId, url));
    },

    rejectSuggestion: (sugId) => {
      get().commit((cur) => opsReject(cur, sugId));
      if (get().selectedSuggestionId === sugId) set({ selectedSuggestionId: null });
    },

    refreshSuggestions: async () => {
      const { videoId, edl } = get();
      if (!videoId || !edl) return;
      try {
        const { suggestions } = await getSuggestions(videoId);
        // Server-sourced refresh: local approve/reject decisions win (the approved
        // v2 layer lives in edl.items regardless), then bring in new/refreshed markers.
        const localById = new Map(edl.suggestions.map((s) => [s.id, s]));
        const merged: EDLSuggestion[] = suggestions.map((s) => {
          const local = localById.get(s.id);
          return local && (local.status === "approved" || local.status === "rejected") ? local : s;
        });
        // keep any local decided suggestions the server didn't return
        const serverIds = new Set(suggestions.map((s) => s.id));
        for (const s of edl.suggestions) {
          if (!serverIds.has(s.id) && (s.status === "approved" || s.status === "rejected")) merged.push(s);
        }
        set({ edl: { ...edl, suggestions: merged } });
      } catch {
        /* non-fatal */
      }
    },

    reset: () => {
      if (ws) { try { ws.close(); } catch { /* ignore */ } ws = null; }
      if (autosaveTimer) clearTimeout(autosaveTimer);
      if (proxyTimer) clearTimeout(proxyTimer);
      set({
        videoId: null, edl: null, origin: null, past: [], future: [], dirty: false,
        selectedItemId: null, selectedTransitionId: null, selectedSuggestionId: null, selectedOverlayId: null,
        previews: {}, generatingSuggestionId: null, brollProgress: null, selStart: null, selEnd: null,
        playhead: 0, playing: false, proxyUrl: null, proxyVersion: 0, proxyRendering: false,
      });
    },
  };
});
