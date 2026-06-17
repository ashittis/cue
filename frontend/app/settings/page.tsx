import { AppShell } from "@/components/layout/AppShell";

export default function SettingsPage() {
  return (
    <AppShell>
      <div className="px-8 py-8">
        <h1 className="text-2xl font-semibold mb-2" style={{ color: "var(--text-primary)" }}>Settings</h1>
        <p style={{ color: "var(--text-muted)" }}>Account and workspace settings — coming soon.</p>
      </div>
    </AppShell>
  );
}
