/**
 * @file Header.tsx
 * @description Application header with logo and theme toggle button.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import ShinxLogo from "./ShinxLogo";
import "./Header.css";

/** Props for the Header component */
interface HeaderProps {
  onThemeToggle?: () => void;
  isDark?: boolean;
}

/**
 * Application header component with branding and theme controls.
 *
 * @param props - Component props
 * @param props.onThemeToggle - Optional callback for theme toggle button
 * @param props.isDark - Current theme state for icon display
 * @returns Sticky header with logo and optional theme toggle
 */
const Header = ({ onThemeToggle, isDark = false }: HeaderProps) => {
  const [showHint, setShowHint] = useState(false);
  const action = isDark ? "Switch to light mode" : "Switch to dark mode";

  useEffect(() => {
    if (!showHint) return;
    const dismiss = (event: KeyboardEvent) => {
      if (event.key === "Escape") setShowHint(false);
    };
    document.addEventListener("keydown", dismiss);
    return () => document.removeEventListener("keydown", dismiss);
  }, [showHint]);

  return (
    <header className="shinx-header" data-mode={isDark ? "dark" : "light"}>
      <ShinxLogo isDark={isDark} />
      {onThemeToggle && (
        <div
          className="shinx-theme-control"
          onMouseEnter={() => setShowHint(true)}
          onMouseLeave={() => setShowHint(false)}
        >
          <button
            type="button"
            aria-label={action}
            onClick={() => {
              setShowHint(false);
              onThemeToggle();
            }}
            onFocus={() => setShowHint(true)}
            onBlur={() => setShowHint(false)}
          >
            {isDark ? <Sun size={20} aria-hidden /> : <Moon size={20} aria-hidden />}
          </button>
          {showHint && <span aria-hidden>{action}</span>}
        </div>
      )}
    </header>
  );
};

export default Header;
