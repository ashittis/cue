"use client";
import { useEffect, useMemo, useState } from "react";
import { getArchetypes } from "@/lib/api";
import type { ArchetypeProfile, CreativeBrief, PipelineType } from "@/types/project";

// What the wizard emits upward: the chosen archetype + a grouped brief patch
// ready to PUT to /api/brief/{id}.
export interface BriefDraft {
  archetype: string;
  patch: Partial<CreativeBrief>;
}

interface Props {
  pipeline: PipelineType;
  step: 1 | 2; // 1 = pick content type, 2 = all questions
  onChange: (draft: BriefDraft) => void;
}

type Group = "audience" | "message" | "tone" | "intent" | "brand" | "casting" | "output";

interface FieldMeta {
  group: Group;
  field: string;
  label: string;
  placeholder?: string;
  multiline?: boolean;
  array?: boolean;
}

// Always-on core fields (shown for every archetype)
const CORE_FIELDS: string[] = ["audience", "language"];

// Map every intake field key → which brief group/sub-field it writes to.
const FIELD_META: Record<string, FieldMeta> = {
  audience: { group: "audience", field: "audience", label: "Audience", placeholder: "e.g. Tier-2 SMB loan agents, 28–45" },
  language: { group: "audience", field: "language", label: "Language", placeholder: "e.g. Tanglish, Telugu, English" },
  product: { group: "message", field: "product", label: "Product" },
  offer: { group: "message", field: "offer", label: "Offer / deal", placeholder: "e.g. 30% off this week only" },
  cta: { group: "message", field: "cta", label: "Call to action", placeholder: "e.g. Shop now" },
  mandatory_claims: { group: "message", field: "mandatory_claims", label: "Mandatory claims / disclaimers", multiline: true, array: true },
  banned_words: { group: "message", field: "banned_words", label: "Banned words / off-limits", array: true },
  core_message: { group: "message", field: "core_message", label: "Core message", multiline: true },
  brand_voice: { group: "brand", field: "brand_voice", label: "Brand voice" },
  visual_refs: { group: "tone", field: "visual_refs", label: "Visual references (link or notes)", array: true },
  teaching_points: { group: "message", field: "teaching_points", label: "Teaching points", multiline: true, array: true },
  story_premise: { group: "intent", field: "story_premise", label: "Story premise", multiline: true },
  emotional_register: { group: "tone", field: "emotional_register", label: "Emotional register", placeholder: "e.g. comedic, emotional, hype" },
  topic_focus: { group: "intent", field: "topic_focus", label: "Topic focus" },
  claim: { group: "message", field: "claim", label: "The claim / result" },
  occasion: { group: "intent", field: "occasion", label: "Occasion" },
  music_vibe: { group: "tone", field: "music_vibe", label: "Music vibe" },
  // Localisation & casting (descriptive locale params — never identifies real people)
  region: { group: "audience", field: "region", label: "Region / cultural setting", placeholder: "e.g. 1980s South-Indian small town" },
  regional_appearance: { group: "casting", field: "regional_appearance", label: "Regional appearance", placeholder: "e.g. South Indian" },
  wardrobe: { group: "casting", field: "wardrobe", label: "Wardrobe", placeholder: "e.g. cotton veshti & saree" },
  settings: { group: "casting", field: "settings", label: "Settings / world", placeholder: "e.g. small-town shops, scooters" },
};

// Localisation fields shown for every archetype (Pipeline A generation reads them).
const LOCALISATION_FIELDS = ["region", "regional_appearance", "wardrobe", "settings"];

const DEFAULT_BY_PIPELINE: Record<PipelineType, string> = {
  A: "brand_marketing",
  B: "podcast_clip",
  C: "podcast_clip",
};

function buildPatch(
  archetype: string,
  intensity: number | null,
  values: Record<string, string>,
): Partial<CreativeBrief> {
  const groups: Record<Group, Record<string, unknown>> = {
    audience: {}, message: {}, tone: {}, intent: {}, brand: {}, casting: {}, output: {},
  };
  for (const [key, raw] of Object.entries(values)) {
    const val = raw.trim();
    if (!val) continue;
    const meta = FIELD_META[key];
    if (!meta) continue;
    groups[meta.group][meta.field] = meta.array
      ? val.split(",").map((s) => s.trim()).filter(Boolean)
      : val;
  }
  const patch: Partial<CreativeBrief> = { archetype, intensity };
  for (const g of Object.keys(groups) as Group[]) {
    if (Object.keys(groups[g]).length > 0) patch[g] = groups[g];
  }
  return patch;
}

export function BriefWizard({ pipeline, step, onChange }: Props) {
  const [archetypes, setArchetypes] = useState<ArchetypeProfile[]>([]);
  const [sequenceKeys, setSequenceKeys] = useState<string[]>([]);
  const [selected, setSelected] = useState<string>(DEFAULT_BY_PIPELINE[pipeline]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [intensity, setIntensity] = useState<number | null>(null);
  const [aiDisclosure, setAiDisclosure] = useState(true);
  const [watermark, setWatermark] = useState(false);
  const [deliveryMode, setDeliveryMode] = useState<"voiceover" | "dialogue">("voiceover");
  const [error, setError] = useState("");

  useEffect(() => {
    getArchetypes()
      .then((r) => {
        setArchetypes(r.archetypes);
        setSequenceKeys(r.sequence_use_cases ?? []);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load archetypes"));
  }, []);

  // Pipeline C shows the Sequence use-case picker (podcast / interview / …); A & B
  // show the full archetype set.
  const shown = useMemo(() => {
    if (pipeline === "C" && sequenceKeys.length) {
      return archetypes.filter((a) => sequenceKeys.includes(a.key));
    }
    return archetypes;
  }, [archetypes, sequenceKeys, pipeline]);

  // Keep the selection valid when the shown set changes (e.g. switching to C).
  // Adjust-state-during-render keyed on the shown set so we don't loop.
  const shownKey = shown.map((a) => a.key).join(",");
  const [prevShownKey, setPrevShownKey] = useState("");
  if (shownKey !== prevShownKey) {
    setPrevShownKey(shownKey);
    if (shown.length && !shown.some((a) => a.key === selected)) {
      setSelected(shown[0].key);
    }
  }

  const active = useMemo(
    () => archetypes.find((a) => a.key === selected),
    [archetypes, selected],
  );

  // The adaptive field set: always-on core + this archetype's intake_fields.
  const fields = useMemo(() => {
    const set = [...CORE_FIELDS, ...(active?.intake_fields ?? [])];
    return Array.from(new Set(set)).filter((k) => FIELD_META[k]);
  }, [active]);

  // Emit the draft whenever anything changes (controlled — parent owns submit).
  useEffect(() => {
    const patch = buildPatch(selected, intensity, values);
    patch.brand = { ...((patch.brand as Record<string, unknown>) || {}), ai_disclosure: aiDisclosure, watermark };
    if (pipeline === "A") {
      patch.output = { ...((patch.output as Record<string, unknown>) || {}), delivery_mode: deliveryMode };
    }
    onChange({ archetype: selected, patch });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, values, intensity, aiDisclosure, watermark, deliveryMode]);

  const resolvedIntensity = intensity ?? active?.default_intensity ?? 0.5;

  function renderField(key: string) {
    const meta = FIELD_META[key];
    return (
      <div key={key} style={meta.multiline ? { gridColumn: "1 / -1" } : undefined}>
        <label style={{ display: "block", fontSize: 11, color: "var(--text-muted)", marginBottom: 4 }}>
          {meta.label}
        </label>
        {meta.multiline ? (
          <textarea
            value={values[key] ?? ""}
            onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}
            placeholder={meta.placeholder}
            rows={2}
            style={inputStyle}
          />
        ) : (
          <input
            value={values[key] ?? ""}
            onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}
            placeholder={meta.placeholder}
            style={inputStyle}
          />
        )}
      </div>
    );
  }

  // ── Step 1: pick the content type (archetype) ─────────────────────────────
  if (step === 1) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <label style={{ display: "block", fontSize: 12, color: "var(--text-muted)" }}>
          {pipeline === "C" ? "What kind of long-form is this?" : "What are you making?"}
        </label>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          {shown.map((a) => (
            <button
              key={a.key}
              type="button"
              onClick={() => setSelected(a.key)}
              style={{
                background: selected === a.key ? "var(--accent-blue)18" : "var(--elevated)",
                border: `1px solid ${selected === a.key ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                borderRadius: 8,
                padding: "10px 12px",
                cursor: "pointer",
                textAlign: "left",
              }}
            >
              <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)", marginBottom: 3 }}>
                {a.label}
              </div>
              <div style={{ fontSize: 10.5, color: "var(--text-muted)", lineHeight: 1.35 }}>{a.summary}</div>
            </button>
          ))}
        </div>
        {active && (
          <div style={{ fontSize: 11, color: "var(--text-muted)", lineHeight: 1.5 }}>
            Cue defaults the rest from this archetype — {active.cut_rhythm} cuts, {active.caption_density.replace("_", "-")} captions,
            {" "}{active.duration_range[0]}–{active.duration_range[1]}s. Continue to fine-tune, or just ship.
          </div>
        )}
        {error && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{error}</div>}
      </div>
    );
  }

  // ── Step 2: all the questions (horizontal 2-column layout) ────────────────
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
        Brief for <strong style={{ color: "var(--text-body)" }}>{active?.label ?? selected}</strong> — everything is optional; Cue fills the rest.
      </div>

      {/* Core + archetype-specific intake fields */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
        {fields.map(renderField)}
      </div>

      {/* Localisation & casting — descriptive locale params, never profiling.
          Not shown for Pipeline C (Sequence edits real uploaded footage, so there
          is nothing to cast or localise). */}
      {pipeline !== "C" && (
      <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: 12 }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-body)", marginBottom: 4 }}>
          Localisation & casting
        </div>
        <div style={{ fontSize: 10.5, color: "var(--text-muted)", lineHeight: 1.45, marginBottom: 10 }}>
          Describe the locale and look so generated people and places read as locally authentic.
          This is descriptive only — Cue never targets or profiles real, identifiable people.
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          {LOCALISATION_FIELDS.map(renderField)}
        </div>
      </div>
      )}

      {/* Delivery mode — voiceover narration vs on-camera dialogue (Pipeline A only).
          Drives the script voice and whether beats animate with lip-synced speech. */}
      {pipeline === "A" && (
        <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: 12 }}>
          <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-body)", marginBottom: 8 }}>
            How should the video be voiced?
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            {([
              { value: "voiceover", label: "Voiceover narration", hint: "Off-camera narration over the visuals" },
              { value: "dialogue", label: "On-camera dialogue", hint: "Characters speak on camera (lip-synced)" },
            ] as const).map((opt) => {
              const on = deliveryMode === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setDeliveryMode(opt.value)}
                  style={{
                    flex: 1, padding: "10px 12px", borderRadius: 6, cursor: "pointer", fontSize: 11,
                    textAlign: "left",
                    background: on ? "var(--accent-blue)18" : "var(--elevated)",
                    border: `1px solid ${on ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                    color: on ? "var(--accent-blue)" : "var(--text-muted)",
                  }}
                >
                  <div style={{ fontWeight: 600, marginBottom: 3 }}>{on ? "✓ " : ""}{opt.label}</div>
                  <div style={{ fontSize: 10, lineHeight: 1.35, color: "var(--text-muted)" }}>{opt.hint}</div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* AI disclosure & watermark (v2 locale caution) */}
      <div style={{ display: "flex", gap: 8 }}>
        {([
          { on: aiDisclosure, set: setAiDisclosure, label: "AI-generated label" },
          { on: watermark, set: setWatermark, label: "Watermark" },
        ] as const).map((t) => (
          <button
            key={t.label}
            type="button"
            onClick={() => t.set(!t.on)}
            style={{
              flex: 1, padding: "8px 10px", borderRadius: 6, cursor: "pointer", fontSize: 11,
              textAlign: "left",
              background: t.on ? "var(--accent-blue)18" : "var(--elevated)",
              border: `1px solid ${t.on ? "var(--accent-blue)" : "var(--border-subtle)"}`,
              color: t.on ? "var(--accent-blue)" : "var(--text-muted)",
            }}
          >
            {t.on ? "✓ " : ""}{t.label}
          </button>
        ))}
      </div>

      {/* Intensity dial (override of the archetype default) */}
      <div>
        <label style={{ display: "block", fontSize: 11, color: "var(--text-muted)", marginBottom: 4 }}>
          Intensity (SFX & transition aggressiveness) — {resolvedIntensity.toFixed(2)}
          {intensity === null && <span style={{ color: "var(--text-muted)" }}> (archetype default)</span>}
        </label>
        <input
          type="range" min={0} max={1} step={0.05}
          value={resolvedIntensity}
          onChange={(e) => setIntensity(parseFloat(e.target.value))}
          style={{ width: "100%" }}
        />
      </div>

      {error && <div style={{ fontSize: 11, color: "var(--destructive)" }}>{error}</div>}
    </div>
  );
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "8px 10px",
  color: "var(--text-primary)",
  fontSize: 13,
  outline: "none",
  boxSizing: "border-box",
  resize: "vertical",
  fontFamily: "inherit",
};
