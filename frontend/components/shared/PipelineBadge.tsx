const COLORS: Record<string, string> = {
  A: "#7B5CF0",
  B: "#00D4A8",
  C: "#F59E0B",
};

export function PipelineBadge({ type }: { type: "A" | "B" | "C" }) {
  const color = COLORS[type] ?? COLORS.B;
  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium"
      style={{
        backgroundColor: `${color}20`,
        color,
      }}
    >
      <span
        className="inline-block w-1.5 h-1.5 rounded-full"
        style={{ backgroundColor: color }}
      />
      Pipeline {type}
    </span>
  );
}
