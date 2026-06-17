import { ProjectStatus } from "@/types/project";

const STYLE: Record<string, { bg: string; text: string; label: string }> = {
  draft:        { bg: "rgba(113,113,122,0.12)", text: "#71717A",  label: "Draft" },
  processing:   { bg: "rgba(245,158,11,0.12)",  text: "#D97706",  label: "Processing" },
  uploading:    { bg: "rgba(245,158,11,0.12)",  text: "#D97706",  label: "Uploading" },
  uploaded:     { bg: "rgba(245,158,11,0.12)",  text: "#D97706",  label: "Uploaded" },
  transcribing: { bg: "rgba(139,92,246,0.12)",  text: "#8B5CF6",  label: "Transcribing" },
  transcribed:  { bg: "rgba(139,92,246,0.12)",  text: "#8B5CF6",  label: "Transcribed" },
  analysing:    { bg: "rgba(79,124,255,0.12)",  text: "#4F7CFF",  label: "Analysing" },
  analysed:     { bg: "rgba(79,124,255,0.12)",  text: "#4F7CFF",  label: "Analysed" },
  rendering:    { bg: "rgba(245,158,11,0.12)",  text: "#D97706",  label: "Rendering" },
  ready:        { bg: "rgba(74,222,128,0.12)",  text: "#4ADE80",  label: "Ready" },
  exported:     { bg: "rgba(79,124,255,0.12)",  text: "#4F7CFF",  label: "Exported" },
  error:        { bg: "rgba(239,68,68,0.12)",   text: "#EF4444",  label: "Error" },
};

export function StatusPill({ status }: { status: ProjectStatus | string }) {
  const s = STYLE[status] ?? STYLE.draft;
  return (
    <span style={{
      display: "inline-flex",
      alignItems: "center",
      padding: "2px 7px",
      borderRadius: 4,
      fontSize: 11,
      fontWeight: 500,
      background: s.bg,
      color: s.text,
      whiteSpace: "nowrap",
      letterSpacing: "0.01em",
    }}>
      {s.label}
    </span>
  );
}
