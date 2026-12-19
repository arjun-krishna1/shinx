import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Header from "../Header";
import ShinxLogo from "../ShinxLogo";
import logo from "../../assets/shinx.svg";

describe("Header", () => {
  it("renders the local logo in the report banner", () => {
    render(<Header />);
    const image = screen.getByRole("img", { name: "SHINX Logo" });
    expect(screen.getByRole("banner")).toContainElement(image);
    expect(image).toHaveAttribute("src", logo);
    expect(image).toHaveStyle({ height: "26px" });
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("preserves custom logo height and alternative text", () => {
    render(<ShinxLogo alt="Custom name" height="32px" />);
    expect(screen.getByRole("img", { name: "Custom name" })).toHaveStyle({ height: "32px" });
  });

  it.each([
    [false, "Switch to dark mode", "invert(1) hue-rotate(180deg)"],
    [true, "Switch to light mode", "none"],
  ] as const)("uses the effective theme when isDark is %s", (isDark, name, filter) => {
    const onThemeToggle = vi.fn();
    render(<Header onThemeToggle={onThemeToggle} isDark={isDark} />);
    const button = screen.getByRole("button", { name });
    expect(button).toHaveAttribute("type", "button");
    expect(screen.getByRole("img")).toHaveStyle({ filter });
    fireEvent.click(button);
    expect(onThemeToggle).toHaveBeenCalledTimes(1);
  });

  it("shows a pointer and keyboard hint and dismisses it without toggling", () => {
    const onThemeToggle = vi.fn();
    render(<Header onThemeToggle={onThemeToggle} />);
    const name = "Switch to dark mode";
    const button = screen.getByRole("button", { name });
    fireEvent.mouseEnter(button);
    expect(screen.getByText(name)).toBeVisible();
    fireEvent.click(screen.getByText(name));
    expect(onThemeToggle).not.toHaveBeenCalled();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText(name)).not.toBeInTheDocument();
    fireEvent.mouseEnter(button);
    fireEvent.mouseLeave(button);
    expect(screen.queryByText(name)).not.toBeInTheDocument();
    fireEvent.focus(button);
    expect(screen.getByText(name)).toBeVisible();
    fireEvent.keyDown(button, { key: "Escape" });
    expect(screen.queryByText(name)).not.toBeInTheDocument();
    expect(button).toHaveAccessibleName(name);
    expect(onThemeToggle).not.toHaveBeenCalled();
  });
});
