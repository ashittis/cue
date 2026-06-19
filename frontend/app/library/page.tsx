"use client";
import { useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { getLibrary, uploadLibraryAsset, deleteLibraryAsset } from "@/lib/api";
import type { RepurposeAsset } from "@/types/project";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

export default function LibraryPage() {
  const [assets, setAssets] = useState<RepurposeAsset[]>([]);
  const [label, setLabel] = useState("");
  const [tags, setTags] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  async function refresh() {
    try {
      setAssets(await getLibrary());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load library");
    }
  }

  useEffect(() => {
    getLibrary()
      .then(setAssets)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load library"));
  }, []);

  async function handleFile(file: File) {
    setUploading(true);
    setError("");
    try {
      await uploadLibraryAsset(file, label.trim() || file.name, tags.trim());
      setLabel(""); setTags("");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function remove(id: string) {
    await deleteLibraryAsset(id);
    setAssets((prev) => prev.filter((a) => a.id !== id));
  }

  return (
    <AppShell>
      <div className="px-8 py-8">
        <h1 className="text-2xl font-semibold mb-1" style={{ color: "var(--text-primary)" }}>Library</h1>
        <p style={{ color: "var(--text-muted)", marginBottom: 20, fontSize: 13 }}>
          Repurpose footage store — Cue retrieves matching clips from here before generating b-roll.
        </p>

        {/* Upload row */}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 24 }}>
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Label (e.g. city skyline drone)"
            style={fieldStyle}
          />
          <input
            value={tags}
            onChange={(e) => setTags(e.target.value)}
            placeholder="Tags, comma-separated"
            style={fieldStyle}
          />
          <input
            ref={fileRef}
            type="file"
            accept="video/*,image/*"
            style={{ display: "none" }}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
          />
          <button
            onClick={() => fileRef.current?.click()}
            disabled={uploading}
            style={{
              background: "var(--accent-teal)", border: "none", borderRadius: 6,
              padding: "8px 16px", fontSize: 13, fontWeight: 600, color: "#06281f",
              cursor: uploading ? "not-allowed" : "pointer", opacity: uploading ? 0.7 : 1,
            }}
          >
            {uploading ? "Uploading…" : "+ Add asset"}
          </button>
        </div>

        {error && <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 12 }}>{error}</div>}

        {assets.length === 0 ? (
          <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No assets yet — add clips you want to reuse.</p>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 14 }}>
            {assets.map((a) => (
              <div key={a.id} style={{
                background: "var(--surface)", border: "1px solid var(--border-subtle)",
                borderRadius: 10, overflow: "hidden",
              }}>
                <div style={{ aspectRatio: "9/16", background: "var(--elevated)", position: "relative" }}>
                  {a.kind === "image" ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={`${BASE}${a.storage_path}`} alt={a.label}
                         style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                  ) : (
                    <video src={`${BASE}${a.storage_path}`} muted preload="metadata"
                           style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                  )}
                </div>
                <div style={{ padding: "8px 10px" }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)", marginBottom: 2,
                                overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {a.label}
                  </div>
                  <div style={{ fontSize: 10, color: "var(--text-muted)", marginBottom: 6 }}>
                    {a.kind}{a.duration ? ` · ${a.duration.toFixed(1)}s` : ""}{a.tags ? ` · ${a.tags}` : ""}
                  </div>
                  <button onClick={() => remove(a.id)} style={{
                    background: "transparent", border: "1px solid var(--border-subtle)", borderRadius: 5,
                    padding: "3px 10px", fontSize: 11, color: "var(--text-muted)", cursor: "pointer",
                  }}>
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}

const fieldStyle: React.CSSProperties = {
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "8px 10px",
  color: "var(--text-primary)",
  fontSize: 13,
  outline: "none",
  minWidth: 220,
};
