import { fireEvent, render, screen } from "@testing-library/react";
import Header from "../Header";
import { vi, describe, it, expect } from "vitest";
import type {
  MockAppBarProps,
  MockAppBarLogoProps,
  MockFlexProps,
  MockStackProps,
  MockButtonProps,
  MockTooltipProps,
  MockPopoverProps,
  MockTextProps,
} from "../../test-utils/mockTypes";

// Mock Kaizen components
vi.mock("@kui/react", () => ({
  AppBar: ({ slotLeft, slotRight, ...props }: MockAppBarProps) => (
    <header data-testid="app-bar" {...props}>
      {slotLeft}
      {slotRight}
    </header>
  ),
  AppBarLogo: ({ size, ...props }: MockAppBarLogoProps) => (
    <div data-testid="app-bar-logo" data-size={size} {...props}>
      Logo
    </div>
  ),
  Flex: ({ children, ...props }: MockFlexProps) => (
    <div data-testid="flex" {...props}>
      {children}
    </div>
  ),
  Stack: ({ children, ...props }: MockStackProps) => (
    <div data-testid="stack" {...props}>
      {children}
    </div>
  ),
  Button: ({ children, onClick, ...props }: MockButtonProps) => (
    <button role="button" onClick={onClick} {...props}>
      {children}
    </button>
  ),
  Tooltip: ({ children, slotContent, ...props }: MockTooltipProps) => (
    <div data-testid="tooltip" {...props}>
      <div data-testid="tooltip-content">{slotContent}</div>
      {children}
    </div>
  ),
  Popover: ({ children, slotTrigger, slotContent, ...props }: MockPopoverProps) => (
    <div data-testid="popover" {...props}>
      <div data-testid="popover-trigger">{slotTrigger}</div>
      <div data-testid="popover-content">{slotContent || children}</div>
    </div>
  ),
  Text: ({ children, kind, ...props }: MockTextProps) => (
    <span data-kind={kind} {...props}>
      {children}
    </span>
  ),
  useTheme: () => ({ theme: "light" }),
}));

// Mock logo components
vi.mock("../ShinxLogo", () => ({
  __esModule: true,
  default: () => <div data-testid="shinx-logo">ShinxLogo</div>,
}));

describe("Header", () => {
  it("renders the logo and title", () => {
    render(<Header />);
    expect(screen.getByTestId("shinx-logo")).toBeInTheDocument();
  });

  it("uses correct AppBar structure", () => {
    render(<Header />);
    expect(screen.getByTestId("app-bar")).toBeInTheDocument();
  });

  it("omits the theme button when no callback is available", () => {
    render(<Header />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it.each([
    [false, "Switch to dark mode"],
    [true, "Switch to light mode"],
  ] as const)("offers the opposite theme when isDark is %s", (isDark, name) => {
    const onThemeToggle = vi.fn();
    render(<Header onThemeToggle={onThemeToggle} isDark={isDark} />);
    fireEvent.click(screen.getByRole("button", { name }));
    expect(onThemeToggle).toHaveBeenCalledTimes(1);
  });
});
