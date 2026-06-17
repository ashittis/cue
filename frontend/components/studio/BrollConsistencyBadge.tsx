"use client";

interface Props {
  composedPrompt?: string;
  qc?: { passed: boolean; violations: { type: string; message: string }[] } | null;
}

export function BrollConsistencyBadge({ composedPrompt, qc }: Props) {
  if (!composedPrompt) return null;

  // Extract [FACE AUTHORITY — Name] from the prompt
  const faceMatches = [...composedPrompt.matchAll(/\[FACE AUTHORITY — ([^\]—]+)/g)];
  const locationMatches = [...composedPrompt.matchAll(/\[LOCATION AUTHORITY — ([^\]—]+)/g)];

  const faces = faceMatches.map((m) => m[1].trim());
  const locations = locationMatches.map((m) => m[1].trim());

  if (faces.length === 0 && locations.length === 0 && !qc) return null;

  const qcPassed = !qc || qc.passed;

  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginTop: 6 }}>
      {faces.map((name) => (
        <span
          key={name}
          title={`Face Authority: ${name}`}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 3,
            padding: "2px 7px",
            borderRadius: 4,
            fontSize: 10,
            fontWeight: 500,
            background: "#7B5CF018",
            color: "#7B5CF0",
            border: "1px solid #7B5CF030",
          }}
        >
          ● {name}
        </span>
      ))}
      {locations.map((loc) => (
        <span
          key={loc}
          title={`Location Authority: ${loc}`}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 3,
            padding: "2px 7px",
            borderRadius: 4,
            fontSize: 10,
            fontWeight: 500,
            background: "#4D7CFE18",
            color: "#4D7CFE",
            border: "1px solid #4D7CFE30",
          }}
        >
          ◆ {loc}
        </span>
      ))}
      {qc && (
        <span
          title={qcPassed ? "Vision QC passed" : qc.violations.map((v) => v.message).join("; ")}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 3,
            padding: "2px 7px",
            borderRadius: 4,
            fontSize: 10,
            fontWeight: 500,
            background: qcPassed ? "#00D4A818" : "#E5484D18",
            color: qcPassed ? "#00D4A8" : "#E5484D",
            border: `1px solid ${qcPassed ? "#00D4A830" : "#E5484D30"}`,
          }}
        >
          {qcPassed ? "✓ QC" : `⚠ ${qc.violations.length} violation${qc.violations.length > 1 ? "s" : ""}`}
        </span>
      )}
    </div>
  );
}
