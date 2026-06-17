"use client";

import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";

export function HealthBadge() {
  const [status, setStatus] = useState<"ok" | "error" | "checking">("checking");

  useEffect(() => {
    getHealth()
      .then((h) => setStatus(h.status === "ok" && h.db === "ok" ? "ok" : "error"))
      .catch(() => setStatus("error"));
  }, []);

  // Muted colors — doesn't compete with primary accent
  const dotColor =
    status === "ok"      ? "#4ADE80" :
    status === "error"   ? "var(--destructive)" :
                           "var(--text-muted)";
  const textColor =
    status === "ok"      ? "var(--text-body)" :
    status === "error"   ? "var(--destructive)" :
                           "var(--text-muted)";
  const label =
    status === "ok"      ? "Connected" :
    status === "error"   ? "Offline" :
                           "Checking…";

  return (
    <div style={{
      display: "flex",
      alignItems: "center",
      gap: 5,
      padding: "4px 10px",
      borderRadius: 6,
      background: "transparent",
      border: "1px solid var(--border-subtle)",
      fontSize: 11,
      fontFamily: "var(--font-ibm-mono, monospace)",
      color: textColor,
    }}>
      <span style={{
        display: "inline-block",
        width: 5,
        height: 5,
        borderRadius: "50%",
        background: dotColor,
        flexShrink: 0,
        opacity: status === "ok" ? 0.8 : 1,
      }} />
      {label}
    </div>
  );
}
