import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import Header from "../components/Header";
import { useThemeMode } from "../hooks/useThemeMode";
import type { ThemeValue } from "../types/Theme";

vi.mock("../pages/Report", () => ({
  default: function HeaderOnly({
    currentTheme,
    onThemeChange,
  }: {
    currentTheme: ThemeValue;
    onThemeChange: (theme: ThemeValue) => void;
  }) {
    const { isDark, toggleTheme } = useThemeMode(currentTheme, onThemeChange);
    return <Header isDark={isDark} onThemeToggle={toggleTheme} />;
  },
}));

describe("Standalone theme preferences", () => {
  beforeEach(() => {
    vi.stubGlobal("matchMedia", () => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    localStorage.clear();
    document.documentElement.classList.remove("nv-dark", "nv-light");
  });

  it("respects saved light mode and persists toggles across remounts", () => {
    localStorage.setItem("kui-theme", "light");
    const { unmount } = render(<App />);
    expect(document.documentElement).toHaveClass("nv-light");
    fireEvent.click(screen.getByRole("button", { name: "Switch to dark mode" }));
    expect(localStorage.getItem("kui-theme")).toBe("dark");
    unmount();
    render(<App />);
    expect(document.documentElement).toHaveClass("nv-dark");
    expect(screen.getByRole("button", { name: "Switch to light mode" })).toBeVisible();
  });

  it.each(["system", "unexpected"])("falls back to system for %s", saved => {
    localStorage.setItem("kui-theme", saved);
    render(<App />);
    expect(document.documentElement).toHaveClass("nv-dark");
    expect(screen.getByRole("img")).toHaveStyle({ filter: "none" });
  });

  it("tracks system changes until the reader chooses a mode", () => {
    const media = Object.assign(new EventTarget(), { matches: false });
    vi.stubGlobal("matchMedia", () => media);
    render(<App />);
    expect(document.documentElement).toHaveClass("nv-light");

    const change = (dark: boolean) => {
      media.matches = dark;
      act(() => {
        media.dispatchEvent(new Event("change"));
      });
    };
    change(true);
    expect(document.documentElement).toHaveClass("nv-dark");
    expect(screen.getByRole("img")).toHaveStyle({ filter: "none" });
    expect(localStorage.getItem("kui-theme")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Switch to light mode" }));
    change(false);
    change(true);
    expect(document.documentElement).toHaveClass("nv-light");
    expect(screen.getByRole("img")).toHaveStyle({ filter: "invert(1) hue-rotate(180deg)" });
  });

  it("still toggles in memory when storage is blocked", () => {
    const blocked = () => {
      throw new DOMException("Blocked", "SecurityError");
    };
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(blocked);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(blocked);
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Switch to light mode" }));
    expect(document.documentElement).toHaveClass("nv-light");
    expect(screen.getByRole("button", { name: "Switch to dark mode" })).toBeVisible();
  });
});
