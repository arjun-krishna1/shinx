/**
 * @file App.tsx
 * @description Root application component. Manages theme state and provides
 *              the KUI ThemeProvider context to the entire application.
 * @module app
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { ThemeProvider } from "@kui/react";
import { useState, useEffect } from "react";
import Report from "./pages/Report";
import type { ThemeValue } from "./types/Theme";

const darkQuery = "(prefers-color-scheme: dark)";

function readTheme(): ThemeValue {
  try {
    const saved = localStorage.getItem("kui-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Standalone reports can run without access to browser storage.
  }
  return "system";
}

/**
 * Root application component that manages theme persistence and provides
 * the theme context to all child components.
 *
 * @returns The themed application wrapper
 */
function App() {
  const [preference, setPreference] = useState<ThemeValue>(readTheme);
  const [systemDark, setSystemDark] = useState(() => window.matchMedia(darkQuery).matches);
  const theme = preference === "system" ? (systemDark ? "dark" : "light") : preference;

  useEffect(() => {
    if (preference !== "system") return;
    const media = window.matchMedia(darkQuery);
    const sync = () => setSystemDark(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, [preference]);

  const handleThemeChange = (newTheme: ThemeValue) => {
    setPreference(newTheme);
    try {
      localStorage.setItem("kui-theme", newTheme);
    } catch {
      // Keep the preference in memory when persistence is unavailable.
    }
  };

  useEffect(() => {
    const classes = document.documentElement.classList;
    classes.toggle("nv-dark", theme === "dark");
    classes.toggle("nv-light", theme === "light");
  }, [theme]);

  return (
    <ThemeProvider theme={theme}>
      <Report onThemeChange={handleThemeChange} currentTheme={theme} />
    </ThemeProvider>
  );
}

export default App;
