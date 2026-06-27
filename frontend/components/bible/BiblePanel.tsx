"use client";
import { useState, useRef, useEffect } from "react";
import { ProjectBible, BibleCharacter, BibleLocation, BibleProp } from "@/types/project";
import { api, uploadFile, getProjectGenerations, deleteGeneration, type RenderGeneration } from "@/lib/api";
import { PlusIcon } from "@/components/layout/icons";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

interface Props {
  projectId: string;
  bible: ProjectBible;
  onRefresh: () => void;
}

export function BiblePanel({ projectId, bible, onRefresh }: Props) {
  const [tab, setTab] = useState<"style" | "characters" | "locations" | "props" | "generations">("characters");

  return (
    <div style={{ display: "flex", height: "100%" }}>
      {/* Left nav */}
      <div style={{
        width: 160,
        borderRight: "1px solid var(--border-subtle)",
        padding: "16px 0",
        flexShrink: 0,
      }}>
        {(["characters", "locations", "props", "style", "generations"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{
              display: "block",
              width: "100%",
              textAlign: "left",
              padding: "8px 16px",
              fontSize: 13,
              fontWeight: tab === t ? 600 : 400,
              color: tab === t ? "var(--text-primary)" : "var(--text-muted)",
              background: tab === t ? "var(--elevated)" : "none",
              border: "none",
              cursor: "pointer",
              borderLeft: tab === t ? "2px solid var(--accent-blue)" : "2px solid transparent",
              textTransform: "capitalize",
            }}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflowY: "auto", padding: "20px 24px" }}>
        {tab === "characters" && (
          <CharactersTab projectId={projectId} characters={bible.characters} onRefresh={onRefresh} />
        )}
        {tab === "locations" && (
          <LocationsTab projectId={projectId} locations={bible.locations} onRefresh={onRefresh} />
        )}
        {tab === "props" && (
          <PropsTab projectId={projectId} props={bible.props} onRefresh={onRefresh} />
        )}
        {tab === "style" && (
          <StyleTab projectId={projectId} bible={bible} onRefresh={onRefresh} />
        )}
        {tab === "generations" && (
          <GenerationsTab projectId={projectId} />
        )}
      </div>
    </div>
  );
}

// ── Generations (render history) ─────────────────────────────────────────────
function GenerationsTab({ projectId }: { projectId: string }) {
  const [gens, setGens] = useState<RenderGeneration[]>([]);
  const [loading, setLoading] = useState(true);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProjectGenerations(projectId)
      .then((g) => !cancelled && setGens(g))
      .catch(() => {})
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [projectId]);

  async function remove(id: string) {
    const prev = gens;
    setDeletingId(id);
    setGens((gs) => gs.filter((g) => g.id !== id));  // optimistic
    try {
      await deleteGeneration(id);
    } catch {
      setGens(prev);  // restore on failure
    } finally {
      setDeletingId(null);
    }
  }

  if (loading) return <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Loading…</div>;
  if (gens.length === 0)
    return <div style={{ fontSize: 13, color: "var(--text-muted)" }}>No generations yet. Render a clip and it&apos;ll appear here.</div>;

  return (
    <div>
      <div style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 14 }}>
        Every clip you render is kept here — re-renders don&apos;t overwrite earlier ones.
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 14 }}>
        {gens.map((g) => (
          <div key={g.id} style={{
            background: "var(--surface)", border: "1px solid var(--border-subtle)",
            borderRadius: 10, overflow: "hidden",
          }}>
            <div style={{ aspectRatio: "9/16", background: "var(--elevated)", position: "relative" }}>
              {g.status === "ready" && g.output_url ? (
                <video
                  src={g.output_url.startsWith("/") ? `${BASE}${g.output_url}` : g.output_url}
                  controls preload="metadata"
                  style={{ width: "100%", height: "100%", objectFit: "cover" }}
                />
              ) : (
                <div style={{
                  width: "100%", height: "100%", display: "flex", alignItems: "center",
                  justifyContent: "center", fontSize: 11, color: "var(--destructive)", padding: 8, textAlign: "center",
                }}>
                  {g.error_message ? `Failed: ${g.error_message}` : "Render failed"}
                </div>
              )}
            </div>
            <div style={{ padding: "8px 10px", display: "flex", flexDirection: "column", gap: 3 }}>
              <span style={{ fontSize: 11, color: "var(--text-primary)", textTransform: "capitalize" }}>
                {(g.platform || "").replace(/_/g, " ")} · {g.caption_style || "no captions"}
              </span>
              <span style={{ fontSize: 10, color: "var(--text-muted)" }}>
                {g.created_at ? new Date(g.created_at).toLocaleString() : ""}
              </span>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 2 }}>
                {g.status === "ready" && g.output_url ? (
                  <a
                    href={g.output_url.startsWith("/") ? `${BASE}${g.output_url}` : g.output_url}
                    download
                    style={{ fontSize: 11, color: "var(--accent-blue)", textDecoration: "none" }}
                  >
                    ↓ Download
                  </a>
                ) : <span />}
                <button
                  onClick={() => remove(g.id)}
                  disabled={deletingId === g.id}
                  title="Delete this generation"
                  style={{
                    background: "none", border: "none", cursor: "pointer", padding: 0,
                    fontSize: 11, color: "var(--text-muted)",
                    opacity: deletingId === g.id ? 0.5 : 1,
                  }}
                >
                  {deletingId === g.id ? "Deleting…" : "✕ Delete"}
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Characters ─────────────────────────────────────────────────────────────

function CharactersTab({ projectId, characters, onRefresh }: {
  projectId: string;
  characters: BibleCharacter[];
  onRefresh: () => void;
}) {
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [adding, setAdding] = useState(false);
  const [loading, setLoading] = useState(false);

  async function addChar() {
    if (!name.trim()) return;
    setLoading(true);
    await api.post(`/api/bible/${projectId}/characters`, { name, description: desc });
    setName(""); setDesc(""); setAdding(false); setLoading(false);
    onRefresh();
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
        <span style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>
          Characters ({characters.length})
        </span>
        <button onClick={() => setAdding(true)} style={addBtnStyle}>
          <PlusIcon size={12} /> Add
        </button>
      </div>

      {adding && (
        <div style={cardStyle}>
          <input value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Character name" style={inputStyle} />
          <textarea value={desc} onChange={(e) => setDesc(e.target.value)}
            placeholder="Description (age, appearance, role…)" rows={2}
            style={{ ...inputStyle, resize: "none", marginTop: 8 }} />
          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
            <button onClick={addChar} disabled={loading} style={primaryBtnStyle}>
              {loading ? "Adding…" : "Add Character"}
            </button>
            <button onClick={() => setAdding(false)} style={ghostBtnStyle}>Cancel</button>
          </div>
        </div>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {characters.map((char) => (
          <CharacterCard key={char.id} projectId={projectId} char={char} onRefresh={onRefresh} />
        ))}
        {characters.length === 0 && !adding && (
          <EmptyHint text="No characters yet. Add people, brand mascots, or personas." />
        )}
      </div>
    </div>
  );
}

function CharacterCard({ projectId, char, onRefresh }: {
  projectId: string;
  char: BibleCharacter;
  onRefresh: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [generating, setGenerating] = useState(false);

  async function handlePhotoUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    await uploadFile(`/api/bible/${projectId}/characters/${char.id}/photos`, file);
    onRefresh();
  }

  async function handleGenerateProfile() {
    setGenerating(true);
    try {
      await api.post(`/api/bible/${projectId}/characters/${char.id}/generate-profile`, {});
      onRefresh();
    } finally {
      setGenerating(false);
    }
  }

  async function handleDelete() {
    await api.delete(`/api/bible/${projectId}/characters/${char.id}`);
    onRefresh();
  }

  const primary = char.photos.find((p) => p.is_primary) ?? char.photos[0];

  return (
    <div style={cardStyle}>
      <div style={{ display: "flex", gap: 12 }}>
        {/* Avatar */}
        <div
          onClick={() => fileRef.current?.click()}
          style={{
            width: 52,
            height: 52,
            borderRadius: 8,
            background: "var(--elevated)",
            border: "1px dashed var(--border-strong)",
            cursor: "pointer",
            overflow: "hidden",
            flexShrink: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {primary ? (
            <img src={`${BASE}${primary.storage_path}`} alt={char.name}
              style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          ) : (
            <span style={{ fontSize: 10, color: "var(--text-muted)" }}>+ photo</span>
          )}
        </div>
        <input ref={fileRef} type="file" accept="image/*" style={{ display: "none" }} onChange={handlePhotoUpload} />

        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>{char.name}</div>
          {char.description && (
            <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>{char.description}</div>
          )}
          {char.photos.length > 0 && (
            <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>
              {char.photos.length} photo{char.photos.length !== 1 ? "s" : ""}
            </div>
          )}
        </div>

        <button onClick={handleDelete} style={{ ...ghostBtnStyle, fontSize: 10, color: "var(--destructive)" }}>
          Del
        </button>
      </div>

      {char.profile && !("_stub" in char.profile) ? (
        <div style={{ marginTop: 10, fontSize: 11, color: "var(--text-muted)", lineHeight: 1.6 }}>
          <strong style={{ color: "var(--text-body)" }}>Profile:</strong>{" "}
          {[char.profile.gender, `age ${char.profile.apparent_age}`, char.profile.hair, char.profile.skin_tone]
            .filter(Boolean).join(" · ")}
        </div>
      ) : char.photos.length > 0 ? (
        <button onClick={handleGenerateProfile} disabled={generating}
          style={{ ...primaryBtnStyle, marginTop: 10, fontSize: 11, padding: "4px 10px" }}>
          {generating ? "Analysing…" : "Generate AI profile"}
        </button>
      ) : null}
    </div>
  );
}

// ── Locations ──────────────────────────────────────────────────────────────

function LocationsTab({ projectId, locations, onRefresh }: {
  projectId: string;
  locations: BibleLocation[];
  onRefresh: () => void;
}) {
  const [name, setName] = useState("");
  const [adding, setAdding] = useState(false);

  async function addLoc() {
    if (!name.trim()) return;
    await api.post(`/api/bible/${projectId}/locations`, { name });
    setName(""); setAdding(false); onRefresh();
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
        <span style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>
          Locations ({locations.length})
        </span>
        <button onClick={() => setAdding(true)} style={addBtnStyle}><PlusIcon size={12} /> Add</button>
      </div>
      {adding && (
        <div style={cardStyle}>
          <input value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Location name (e.g. Studio Kitchen)" style={inputStyle} />
          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
            <button onClick={addLoc} style={primaryBtnStyle}>Add</button>
            <button onClick={() => setAdding(false)} style={ghostBtnStyle}>Cancel</button>
          </div>
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {locations.map((loc) => (
          <div key={loc.id} style={cardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>{loc.name}</span>
              <button onClick={() => api.delete(`/api/bible/${projectId}/locations/${loc.id}`).then(onRefresh)}
                style={{ ...ghostBtnStyle, fontSize: 10, color: "var(--destructive)" }}>Del</button>
            </div>
            {loc.description && <p style={{ fontSize: 12, color: "var(--text-muted)", margin: "4px 0 0" }}>{loc.description}</p>}
          </div>
        ))}
        {locations.length === 0 && !adding && <EmptyHint text="Add filming locations or virtual environments." />}
      </div>
    </div>
  );
}

// ── Props ──────────────────────────────────────────────────────────────────

function PropsTab({ projectId, props, onRefresh }: {
  projectId: string;
  props: BibleProp[];
  onRefresh: () => void;
}) {
  const [name, setName] = useState("");
  const [adding, setAdding] = useState(false);

  async function addProp() {
    if (!name.trim()) return;
    await api.post(`/api/bible/${projectId}/props`, { name });
    setName(""); setAdding(false); onRefresh();
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
        <span style={{ fontSize: 14, fontWeight: 600, color: "var(--text-primary)" }}>
          Props ({props.length})
        </span>
        <button onClick={() => setAdding(true)} style={addBtnStyle}><PlusIcon size={12} /> Add</button>
      </div>
      {adding && (
        <div style={cardStyle}>
          <input value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Prop name (e.g. Gold necklace)" style={inputStyle} />
          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
            <button onClick={addProp} style={primaryBtnStyle}>Add</button>
            <button onClick={() => setAdding(false)} style={ghostBtnStyle}>Cancel</button>
          </div>
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {props.map((p) => (
          <div key={p.id} style={cardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>{p.name}</span>
              <button onClick={() => api.delete(`/api/bible/${projectId}/props/${p.id}`).then(onRefresh)}
                style={{ ...ghostBtnStyle, fontSize: 10, color: "var(--destructive)" }}>Del</button>
            </div>
          </div>
        ))}
        {props.length === 0 && !adding && <EmptyHint text="Add recurring props, products, or brand assets." />}
      </div>
    </div>
  );
}

// ── Style ──────────────────────────────────────────────────────────────────

function StyleTab({ projectId, bible, onRefresh }: {
  projectId: string;
  bible: ProjectBible;
  onRefresh: () => void;
}) {
  const [form, setForm] = useState({
    style_preset: bible.style_preset ?? "cinematic",
    palette_intent: bible.palette_intent ?? "",
    tone: bible.tone ?? "",
    mood: bible.mood ?? "",
    avoid: bible.avoid ?? "",
  });
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    await api.patch(`/api/bible/${projectId}/style`, form);
    setSaving(false);
    onRefresh();
  }

  const presets = ["cinematic", "lifestyle", "documentary", "luxury", "ugc", "corporate"];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div>
        <label style={labelStyle}>Visual preset</label>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {presets.map((p) => (
            <button key={p} onClick={() => setForm((f) => ({ ...f, style_preset: p }))}
              style={{
                padding: "5px 12px", borderRadius: 6, fontSize: 12,
                background: form.style_preset === p ? "var(--accent-blue)" : "var(--elevated)",
                border: `1px solid ${form.style_preset === p ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                color: form.style_preset === p ? "#fff" : "var(--text-body)",
                cursor: "pointer", textTransform: "capitalize",
              }}>
              {p}
            </button>
          ))}
        </div>
      </div>

      {[
        { key: "palette_intent", label: "Color palette intent", placeholder: "e.g. warm gold tones, muted earthy" },
        { key: "tone", label: "Tone", placeholder: "e.g. aspirational, playful, authoritative" },
        { key: "mood", label: "Mood", placeholder: "e.g. energetic, luxurious, intimate" },
        { key: "avoid", label: "Avoid", placeholder: "e.g. dark backgrounds, chaotic compositions" },
      ].map(({ key, label, placeholder }) => (
        <div key={key}>
          <label style={labelStyle}>{label}</label>
          <input
            value={(form as Record<string, string>)[key]}
            onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
            placeholder={placeholder}
            style={inputStyle}
          />
        </div>
      ))}

      <button onClick={save} disabled={saving} style={primaryBtnStyle}>
        {saving ? "Saving…" : "Save Style"}
      </button>
    </div>
  );
}

// ── Helpers ────────────────────────────────────────────────────────────────

function EmptyHint({ text }: { text: string }) {
  return (
    <div style={{
      padding: "24px", textAlign: "center", fontSize: 12,
      color: "var(--text-muted)", border: "1px dashed var(--border-subtle)", borderRadius: 8,
    }}>
      {text}
    </div>
  );
}

const cardStyle: React.CSSProperties = {
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 8,
  padding: "12px",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--surface)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "7px 10px",
  color: "var(--text-primary)",
  fontSize: 13,
  outline: "none",
  boxSizing: "border-box",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 11,
  color: "var(--text-muted)",
  marginBottom: 6,
};

const primaryBtnStyle: React.CSSProperties = {
  background: "var(--accent-blue)",
  border: "none",
  borderRadius: 6,
  padding: "7px 14px",
  fontSize: 12,
  fontWeight: 600,
  color: "#fff",
  cursor: "pointer",
};

const ghostBtnStyle: React.CSSProperties = {
  background: "none",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "5px 12px",
  fontSize: 12,
  color: "var(--text-muted)",
  cursor: "pointer",
};

const addBtnStyle: React.CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 4,
  background: "none",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "4px 10px",
  fontSize: 12,
  color: "var(--text-body)",
  cursor: "pointer",
};
