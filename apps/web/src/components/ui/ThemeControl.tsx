"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

type Theme = "day" | "night";
type ThemeContextValue = { theme: Theme; toggleTheme: () => void };

const ThemeContext = createContext<ThemeContextValue | null>(null);
const THEME_STORAGE_KEY = "skyguard-theme";

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>("day");
  const hasSavedPreference = useRef(false);

  useEffect(() => {
    const colorScheme = window.matchMedia("(prefers-color-scheme: dark)");
    let initialTheme: Theme = colorScheme.matches ? "night" : "day";

    try {
      const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (savedTheme === "day" || savedTheme === "night") {
        hasSavedPreference.current = true;
        initialTheme = savedTheme;
      }
    } catch {
      hasSavedPreference.current = false;
    }

    const applyTheme = (nextTheme: Theme) => {
      setTheme(nextTheme);
      document.documentElement.dataset.theme = nextTheme;
    };

    applyTheme(initialTheme);

    const followSystemPreference = (event: MediaQueryListEvent) => {
      if (!hasSavedPreference.current) {
        applyTheme(event.matches ? "night" : "day");
      }
    };

    colorScheme.addEventListener("change", followSystemPreference);
    return () => colorScheme.removeEventListener("change", followSystemPreference);
  }, []);

  function toggleTheme() {
    const nextTheme = theme === "night" ? "day" : "night";
    hasSavedPreference.current = true;
    setTheme(nextTheme);
    document.documentElement.dataset.theme = nextTheme;

    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      // Keep the current selection even when storage is unavailable.
    }
  }

  return <ThemeContext.Provider value={{ theme, toggleTheme }}>{children}</ThemeContext.Provider>;
}

export function ThemeToggle() {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error("ThemeToggle must be rendered inside ThemeProvider.");
  }

  const { theme, toggleTheme } = context;
  const nextTheme = theme === "night" ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      className="sg-btn-shadow inline-flex min-h-11 items-center rounded-[6px] border-2 border-ink bg-surface-muted px-3.5 text-xs font-bold uppercase tracking-wider text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar"
      aria-label={`Switch to ${nextTheme} theme`}
      aria-pressed={theme === "night"}
    >
      {theme === "night" ? "Light theme" : "Dark theme"}
    </button>
  );
}
