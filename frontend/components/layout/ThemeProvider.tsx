"use client";

import { createContext, useContext, useEffect, useState } from "react";

type Theme = "dark" | "light";

interface ThemeContextValue {
  theme: Theme;
  toggle: () => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "dark",
  toggle: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => {
    const saved = localStorage.getItem("cue-theme") as Theme | null;
    applyTheme(saved ?? "dark");
  }, []);

  function applyTheme(t: Theme) {
    setTheme(t);
    const root = document.documentElement;
    root.classList.toggle("light", t === "light");
    // Also drive Tailwind's class-based `dark:` variant (see globals.css).
    root.classList.toggle("dark", t === "dark");
    localStorage.setItem("cue-theme", t);
  }

  function toggle() {
    applyTheme(theme === "dark" ? "light" : "dark");
  }

  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
