import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen" style={{ backgroundColor: "var(--bg-base)" }}>
      <Sidebar />
      <TopBar />
      <main
        className="min-h-screen"
        style={{ marginLeft: 220, paddingTop: 48 }}
      >
        <div style={{ maxWidth: 1600, margin: "0 auto", padding: "20px" }}>
          {children}
        </div>
      </main>
    </div>
  );
}
