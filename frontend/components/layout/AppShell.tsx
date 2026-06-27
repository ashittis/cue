"use client";

import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { useTheme } from "./ThemeProvider";
import { Waves } from "@/components/ui/wave-background";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { theme } = useTheme();
  // Faint white lines read on the dark canvas; switch to faint dark lines in light mode.
  const waveStroke = theme === "light" ? "rgba(10,14,26,0.06)" : "rgba(255,255,255,0.06)";

  return (
    <div className="min-h-screen" style={{ backgroundColor: "var(--bg-base)" }}>
      {/* Global animated wave backdrop — faint lines tuned to the active theme. */}
      <div style={{ position: "fixed", inset: 0, zIndex: 0, pointerEvents: "none" }}>
        <Waves backgroundColor="transparent" strokeColor={waveStroke} pointerSize={0.4} />
      </div>

      <Sidebar />
      <TopBar />
      <main
        className="min-h-screen"
        style={{ marginLeft: 220, paddingTop: 48, position: "relative", zIndex: 1 }}
      >
        <div style={{ maxWidth: 1600, margin: "0 auto", padding: "20px" }}>
          {children}
        </div>
      </main>
    </div>
  );
}
