import { fireEvent, render, screen } from "@testing-library/react";
import Footer from "../Footer";
import { describe, it, expect, vi } from "vitest";
import type {
  MockFlexProps,
  MockPopoverProps,
  MockButtonProps,
  MockStackProps,
  MockTextProps,
  MockAnchorProps,
} from "../../test-utils/mockTypes";

// Mock Kaizen components
vi.mock("@kui/react", () => ({
  Flex: ({ children, ...props }: MockFlexProps) => (
    <div data-testid="flex" {...props}>
      {children}
    </div>
  ),
  Popover: ({ children, slotContent, ...props }: MockPopoverProps) => (
    <div data-testid="popover" {...props}>
      {children}
      <div data-testid="popover-content" style={{ display: "none" }}>
        {slotContent}
      </div>
    </div>
  ),
  Button: ({ children, onClick, kind, ...props }: MockButtonProps) => (
    <button onClick={onClick} data-kind={kind} {...props}>
      {children}
    </button>
  ),
  Stack: ({ children, ...props }: MockStackProps) => (
    <div data-testid="stack" {...props}>
      {children}
    </div>
  ),
  Text: ({ children, kind, ...props }: MockTextProps) => (
    <span data-kind={kind} {...props}>
      {children}
    </span>
  ),
  Anchor: ({ children, href, target, ...props }: MockAnchorProps) => (
    <a href={href} target={target} {...props}>
      {children}
    </a>
  ),
}));

describe("Footer", () => {
  it("renders static text and link", () => {
    render(<Footer />);
    expect(screen.getByText(/Generated with/i)).toBeInTheDocument();
    expect(screen.getByText(/shinx/i)).toBeInTheDocument();
  });

  it("has correct SHINX link", () => {
    render(<Footer />);
    const link = screen.getByText("SHINX");
    expect(link).toHaveAttribute("href", "https://github.com/arjun-krishna1/shinx");
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("has correct test id for footer text", () => {
    render(<Footer />);
    const footerText = screen.getByTestId("footer-shinx");
    expect(footerText).toBeInTheDocument();
  });

  it("renders with correct padding and alignment", () => {
    const { container } = render(<Footer />);
    const flex = container.querySelector('[data-testid="flex"]');
    expect(flex).toHaveAttribute("padding", "density-2xl");
    expect(flex).toHaveAttribute("justify", "center");
    expect(flex).toHaveAttribute("align", "center");
  });

  it("shows embedded notices as text on demand", () => {
    const template = document.createElement("template");
    template.id = "shinx-notices";
    template.content.append("Copyright <example>");
    document.body.append(template);
    try {
      render(<Footer />);
      const toggle = screen.getByText("Software licences and notices");
      const details = toggle.closest("details");
      expect(details).not.toHaveAttribute("open");
      fireEvent.click(toggle);
      expect(details).toHaveAttribute("open");
      expect(screen.getByText("Copyright <example>")).toBeVisible();
    } finally {
      template.remove();
    }
  });
});
