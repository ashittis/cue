"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Modal } from "@/components/shared/Modal";
import { api, updateBrief } from "@/lib/api";
import { PipelineType } from "@/types/project";
import { BriefWizard, type BriefDraft } from "@/components/brief/BriefWizard";

interface Props {
  open: boolean;
  onClose: () => void;
  initialPipeline?: PipelineType;
}

const PIPELINE_OPTIONS = [
  {
    type: "A" as PipelineType,
    label: "Pipeline A",
    sub: "Script → Video",
    desc: "Start with an idea or script. AI generates the full video.",
    color: "var(--accent-violet)",
  },
  {
    type: "B" as PipelineType,
    label: "Pipeline B",
    sub: "Footage → Reel",
    desc: "Upload raw footage. AI edits it into a polished reel.",
    color: "var(--accent-teal)",
  },
  {
    type: "C" as PipelineType,
    label: "Pipeline C",
    sub: "Long-form → Shorts",
    desc: "Drop a long video. AI finds the best moments and auto-edits each into a short.",
    color: "#F59E0B",
  },
];

export function CreateProjectModal({ open, onClose, initialPipeline = "B" }: Props) {
  const router = useRouter();
  const [step, setStep] = useState<1 | 2>(1);
  const [name, setName] = useState("");
  const [pipeline, setPipeline] = useState<PipelineType>(initialPipeline);
  const [videoCount, setVideoCount] = useState(1);
  const [brief, setBrief] = useState<BriefDraft | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Preselect the pipeline the user clicked (e.g. opened from a pipeline card).
  // Adjust-state-during-render (React's recommended pattern) so a fresh open picks
  // up the requested pipeline without an effect.
  const [prevOpen, setPrevOpen] = useState(open);
  if (open !== prevOpen) {
    setPrevOpen(open);
    if (open) setPipeline(initialPipeline);
  }

  // Reset to step 1 on close so the next open starts fresh.
  function close() {
    setStep(1);
    setError("");
    onClose();
  }

  function handleNext() {
    if (!name.trim()) {
      setError("Project name is required");
      return;
    }
    setError("");
    setStep(2);
  }

  async function handleCreate() {
    if (!name.trim()) {
      setError("Project name is required");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const project = await api.post<{ id: string }>("/api/projects", {
        name: name.trim(),
        pipeline_type: pipeline,
        video_count: pipeline === "C" ? 1 : videoCount,
        archetype: brief?.archetype,
      });
      // Persist any brief detail the user filled (best-effort — the brief is
      // already auto-created with the archetype, this just enriches it).
      if (brief && Object.keys(brief.patch).length > 0) {
        try {
          await updateBrief(project.id, brief.patch);
        } catch {
          /* non-fatal: project + default brief already exist */
        }
      }
      close();
      setName("");
      router.push(`/projects/${project.id}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to create project");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Modal open={open} onClose={close} title={step === 1 ? "New Project" : `New Project · ${name || "Untitled"}`} width={680}>
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>

        {step === 1 && (
          <>
            {/* Pipeline selector */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
              {PIPELINE_OPTIONS.map((opt) => (
                <button
                  key={opt.type}
                  onClick={() => setPipeline(opt.type)}
                  style={{
                    background: pipeline === opt.type ? `${opt.color}18` : "var(--elevated)",
                    border: `1px solid ${pipeline === opt.type ? opt.color : "var(--border-subtle)"}`,
                    borderRadius: 8,
                    padding: "12px",
                    cursor: "pointer",
                    textAlign: "left",
                    transition: "all 0.15s",
                  }}
                >
                  <div style={{ fontSize: 12, fontWeight: 600, color: opt.color, marginBottom: 2 }}>
                    {opt.label}
                  </div>
                  <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>{opt.sub}</div>
                  <div style={{ fontSize: 11, color: "var(--text-body)", lineHeight: 1.4 }}>{opt.desc}</div>
                </button>
              ))}
            </div>

            {/* Name + video count. Pipeline C is a single long-form source, so it
                hides the multi-video picker (clips are discovered, not slotted). */}
            <div style={{ display: "grid", gridTemplateColumns: pipeline === "C" ? "1fr" : "2fr 1fr", gap: 12 }}>
              <div>
                <label style={labelStyle}>Project name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleNext()}
                  placeholder="e.g. Jewellery Brand Campaign Q3"
                  style={inputStyle}
                />
              </div>
              {pipeline !== "C" && (
                <div>
                  <label style={labelStyle}>Videos</label>
                  <div style={{ display: "flex", gap: 6 }}>
                    {[1, 3, 5, 10].map((n) => (
                      <button
                        key={n}
                        onClick={() => setVideoCount(n)}
                        style={{
                          flex: 1,
                          background: videoCount === n ? "var(--accent-blue)" : "var(--elevated)",
                          border: `1px solid ${videoCount === n ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                          borderRadius: 6,
                          padding: "8px 0",
                          fontSize: 13,
                          color: videoCount === n ? "#fff" : "var(--text-body)",
                          cursor: "pointer",
                        }}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

          </>
        )}

        {/* Rendered once (not per-step) so the picked archetype + entered fields
            persist when moving between steps. step controls what it shows. */}
        <BriefWizard pipeline={pipeline} step={step} onChange={setBrief} />

        {error && <div style={{ fontSize: 12, color: "var(--destructive)" }}>{error}</div>}

        {/* Footer actions */}
        <div style={{ display: "flex", gap: 8, justifyContent: "space-between", marginTop: 4 }}>
          {step === 2 ? (
            <button onClick={() => setStep(1)} style={ghostBtn}>← Back</button>
          ) : <span />}
          <div style={{ display: "flex", gap: 8 }}>
            {step === 1 ? (
              <button onClick={handleNext} style={primaryBtn(false)}>Next →</button>
            ) : (
              <button onClick={handleCreate} disabled={loading} style={primaryBtn(loading)}>
                {loading ? "Creating…" : "Create Project"}
              </button>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "8px 10px",
  color: "var(--text-primary)",
  fontSize: 14,
  outline: "none",
  boxSizing: "border-box",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 12,
  color: "var(--text-muted)",
  marginBottom: 6,
};

const ghostBtn: React.CSSProperties = {
  background: "none",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "10px 18px",
  fontSize: 13,
  color: "var(--text-muted)",
  cursor: "pointer",
};

function primaryBtn(disabled: boolean): React.CSSProperties {
  return {
    background: disabled ? "var(--elevated)" : "var(--accent-blue)",
    border: "none",
    borderRadius: 6,
    padding: "10px 22px",
    fontSize: 14,
    fontWeight: 600,
    color: disabled ? "var(--text-muted)" : "#fff",
    cursor: disabled ? "not-allowed" : "pointer",
  };
}
