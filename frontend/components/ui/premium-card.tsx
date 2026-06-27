"use client";

import { cn } from "@/lib/utils";

interface PremiumCardProps {
  /** Accent as an "r,g,b" triplet — drives the tint, border, and sheen. */
  accent?: string;
  className?: string;
  children: React.ReactNode;
  onClick?: () => void;
  /** Keep the colored glow/border on without hover (for a featured card). */
  glow?: boolean;
}

/**
 * Shared "premium" card chrome — a themed surface with a colored corner glow,
 * a dot-grid that fades in on hover, and a gradient border sheen. Mirrors the
 * bento-grid card so projects / analytics / pipelines all read as one family.
 */
export function PremiumCard({ accent = "79,124,255", className, children, onClick, glow }: PremiumCardProps) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "group relative rounded-xl overflow-hidden transition-all duration-300",
        "hover:-translate-y-0.5 will-change-transform",
        onClick ? "cursor-pointer" : "",
        className,
      )}
      style={{ background: "var(--surface)", border: `1px solid rgba(${accent},${glow ? 0.4 : 0.18})` }}
    >
      {/* Colored corner glow */}
      <div
        className={cn(
          "absolute inset-0 transition-opacity duration-300",
          glow ? "opacity-100" : "opacity-60 group-hover:opacity-100",
        )}
        style={{ background: `radial-gradient(120% 90% at 0% 0%, rgba(${accent},0.14), transparent 55%)` }}
      />
      {/* Dot grid */}
      <div
        className={cn(
          "absolute inset-0 transition-opacity duration-300",
          glow ? "opacity-100" : "opacity-0 group-hover:opacity-100",
          "bg-[radial-gradient(circle_at_center,rgba(10,14,26,0.05)_1px,transparent_1px)] dark:bg-[radial-gradient(circle_at_center,rgba(255,255,255,0.045)_1px,transparent_1px)] bg-[length:5px_5px]",
        )}
      />
      {/* Gradient border sheen */}
      <div
        className={cn(
          "absolute inset-0 -z-10 rounded-xl p-px transition-opacity duration-300",
          glow ? "opacity-100" : "opacity-0 group-hover:opacity-100",
        )}
        style={{ background: `linear-gradient(135deg, rgba(${accent},0.45), transparent 55%)` }}
      />
      <div className="relative">{children}</div>
    </div>
  );
}
