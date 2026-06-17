import { CSSProperties } from "react";

interface MonoTextProps {
  children: React.ReactNode;
  className?: string;
  style?: CSSProperties;
  size?: "xs" | "sm";
}

export function MonoText({ children, className = "", style, size = "xs" }: MonoTextProps) {
  return (
    <span
      className={`${size === "xs" ? "text-xs" : "text-sm"} ${className}`}
      style={{
        fontFamily: "var(--font-ibm-mono)",
        color: "var(--text-muted)",
        ...style,
      }}
    >
      {children}
    </span>
  );
}
