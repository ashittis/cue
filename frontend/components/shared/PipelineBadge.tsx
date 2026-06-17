export function PipelineBadge({ type }: { type: "A" | "B" }) {
  const isA = type === "A";
  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium"
      style={{
        backgroundColor: isA ? "#7B5CF020" : "#00D4A820",
        color: isA ? "#7B5CF0" : "#00D4A8",
      }}
    >
      <span
        className="inline-block w-1.5 h-1.5 rounded-full"
        style={{ backgroundColor: isA ? "#7B5CF0" : "#00D4A8" }}
      />
      Pipeline {type}
    </span>
  );
}
