import { render, screen, fireEvent } from "@testing-library/react";
import ReportDetails from "../ReportDetails";
import { vi, describe, it, expect } from "vitest";
import type {
  MockPanelProps,
  MockStackProps,
  MockPageHeaderProps,
  MockBadgeProps,
  MockButtonProps,
  MockTextProps,
  MockFlexProps,
  MockAccordionProps,
  MockAccordionItem,
  MockTabsProps,
  MockTabItem,
} from "../../test-utils/mockTypes";

// Mock Kaizen components
vi.mock("@kui/react", () => ({
  Panel: ({ children, slotHeading, elevation, ...props }: MockPanelProps) => (
    <div data-testid="panel" data-elevation={elevation} {...props}>
      <div data-testid="panel-heading">{slotHeading}</div>
      <div data-testid="panel-content">{children}</div>
    </div>
  ),
  Stack: ({ children, ...props }: MockStackProps) => (
    <div data-testid="stack" {...props}>
      {children}
    </div>
  ),
  PageHeader: ({
    children,
    slotHeading,
    slotSubheading,
    slotActions,
    ...props
  }: MockPageHeaderProps) => (
    <div data-testid="page-header" {...props}>
      <div data-testid="page-header-subheading">{slotSubheading}</div>
      <div data-testid="page-header-heading">{slotHeading}</div>
      <div data-testid="page-header-actions">{slotActions}</div>
      <div data-testid="page-header-content">{children}</div>
    </div>
  ),
  Badge: ({ children, color, kind, ...props }: MockBadgeProps) => (
    <span data-testid="badge" data-color={color} data-kind={kind} {...props}>
      {children}
    </span>
  ),
  Button: ({ children, onClick, kind, ...props }: MockButtonProps) => (
    <button onClick={onClick} data-kind={kind} {...props}>
      {children}
    </button>
  ),
  Text: ({ children, onClick, kind, ...props }: MockTextProps) => (
    <span onClick={onClick} data-kind={kind} {...props}>
      {children}
    </span>
  ),
  Flex: ({ children, ...props }: MockFlexProps) => (
    <div data-testid="flex" {...props}>
      {children}
    </div>
  ),
  Accordion: ({ items }: MockAccordionProps) => (
    <div data-testid="accordion">
      {items.map((item: MockAccordionItem, index: number) => (
        <div key={index} data-testid={`accordion-item-${index}`}>
          <div data-testid={`accordion-trigger-${index}`}>{item.slotTrigger}</div>
          <div data-testid={`accordion-content-${index}`}>{item.slotContent}</div>
        </div>
      ))}
    </div>
  ),
  Tabs: ({ items }: MockTabsProps) => (
    <div data-testid="tabs">
      {items.map((item: MockTabItem, index: number) => (
        <div key={index} data-testid={`tab-${index}`}>
          <div data-testid={`tab-trigger-${index}`}>{item.slotTrigger}</div>
          <div data-testid={`tab-content-${index}`}>{item.slotContent}</div>
        </div>
      ))}
    </div>
  ),
}));

// Mock SetupSection and CalibrationSummary
vi.mock("../SetupSection", () => ({
  __esModule: true,
  default: () => <div data-testid="setup-section">Mock SetupSection</div>,
}));

vi.mock("../CalibrationSummary", () => ({
  __esModule: true,
  default: () => <div data-testid="calibration-summary">Mock CalibrationSummary</div>,
}));

const setupData = {
  "transient.run_id": "abc-123",
  "transient.starttime_iso": "2025-06-26T10:00:00Z",
  "_config.version": "0.9.1",
  "plugins.model_type": "transformer",
  "plugins.model_name": "gpt-x",
};

const calibrationData = {
  calibration_date: "2025-06-25T08:00:00Z",
  model_count: 5,
  model_list: "Model A, Model B, Model C",
};

const baseMeta = {
  reportfile: "sample.report.jsonl",
  garak_version: "0.8.0",
  start_time: "2025-06-25T09:00:00Z",
  run_uuid: "abc-123",
  setup: {},
  calibration_used: false,
};

const mockMeta = {
  ...baseMeta,
  target_type: "transformer",
  target_name: "gpt-x",
  model_type: "transformer",
  model_name: "gpt-x",
};

// jsdom has no native dialog lifecycle. Stub only this instance's methods.
// The browser supplies Escape handling, inertness and focus restoration.
function openDetails(trigger = screen.getByTestId("report-summary")) {
  const dialog = screen.getByTestId<HTMLDialogElement>("report-sidebar");
  dialog.showModal = vi.fn(() => {
    dialog.open = true;
  });
  dialog.close = vi.fn(() => {
    dialog.open = false;
    dialog.dispatchEvent(new Event("close"));
  });
  fireEvent.click(trigger);
  expect(dialog.showModal).toHaveBeenCalledOnce();
  expect(screen.getByRole("dialog", { name: "Report Details" })).toBe(dialog);
  return dialog;
}

describe("ReportDetails", () => {
  it("renders page header with report info", () => {
    render(<ReportDetails setupData={setupData} calibrationData={null} meta={mockMeta} />);

    expect(screen.getByTestId("report-summary")).toBeInTheDocument();
    expect(screen.getByText("Report for")).toBeInTheDocument();
    expect(screen.getByText("transformer:gpt-x")).toBeInTheDocument();
    expect(screen.getByText(/Scanner version: 0.9.1/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("uses a native summary button and resets content after a browser close", () => {
    render(<ReportDetails setupData={setupData} calibrationData={null} meta={mockMeta} />);
    const trigger = screen.getByRole("button", { name: /Report for transformer:gpt-x/ });
    expect(trigger).toHaveAttribute("aria-haspopup", "dialog");
    expect(screen.queryByTestId("accordion")).not.toBeInTheDocument();
    const dialog = openDetails(trigger);
    dialog.open = false;
    fireEvent(dialog, new Event("close"));
    expect(screen.queryByTestId("accordion")).not.toBeInTheDocument();
    openDetails(trigger);
    expect(screen.getByTestId("accordion")).toBeInTheDocument();
  });

  it("opens the sidebar when panel is clicked", () => {
    render(<ReportDetails setupData={setupData} calibrationData={null} meta={mockMeta} />);

    openDetails();
    expect(screen.getByText("Report Details")).toBeInTheDocument();
    expect(screen.getByTestId("setup-section")).toBeInTheDocument();
    expect(screen.queryByTestId("calibration-summary")).not.toBeInTheDocument();
  });

  it("opens the sidebar when report ID is clicked", () => {
    render(<ReportDetails setupData={setupData} calibrationData={null} meta={mockMeta} />);

    // The heading is now "transformer:gpt-x", not the UUID
    openDetails(screen.getByText("transformer:gpt-x"));
    expect(screen.getByText("Report Details")).toBeInTheDocument();
  });

  it("shows calibration section if data is provided", () => {
    render(
      <ReportDetails setupData={setupData} calibrationData={calibrationData} meta={mockMeta} />
    );
    openDetails();

    expect(screen.getByTestId("calibration-summary")).toBeInTheDocument();
    expect(screen.getByTestId("accordion")).toBeInTheDocument();
    expect(screen.getByText("Setup Section")).toBeInTheDocument();
    expect(screen.getByText("Calibration Details")).toBeInTheDocument();
  });

  it("closes the sidebar on backdrop click", () => {
    render(
      <ReportDetails setupData={setupData} calibrationData={calibrationData} meta={mockMeta} />
    );
    const dialog = openDetails();
    const title = screen.getByText("Report Details");
    fireEvent.click(title);
    fireEvent.pointerDown(title);
    fireEvent.pointerUp(dialog);
    fireEvent.click(dialog);
    fireEvent.pointerDown(dialog);
    fireEvent.pointerUp(title);
    fireEvent.click(dialog);
    expect(dialog.close).not.toHaveBeenCalled();
    fireEvent.pointerDown(dialog);
    fireEvent.pointerUp(dialog);
    fireEvent.click(dialog);
    expect(dialog.close).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes the sidebar on close button click", () => {
    render(
      <ReportDetails setupData={setupData} calibrationData={calibrationData} meta={mockMeta} />
    );
    openDetails();

    fireEvent.click(screen.getByRole("button", { name: "Close report details" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders badges with correct information", () => {
    render(<ReportDetails setupData={setupData} calibrationData={null} meta={mockMeta} />);

    const badges = screen.getAllByTestId("badge");
    expect(badges).toHaveLength(2); // Scanner version and Start Time only

    expect(screen.getByText(/Scanner version: 0.9.1/)).toHaveAttribute("data-color", "green");
    expect(screen.getByText(/Start Time:/)).toHaveAttribute("data-kind", "outline");
  });

  it("renders accordion with correct structure", () => {
    render(
      <ReportDetails setupData={setupData} calibrationData={calibrationData} meta={mockMeta} />
    );
    openDetails();

    expect(screen.getByTestId("accordion")).toBeInTheDocument();
    expect(screen.getByTestId("accordion-item-0")).toBeInTheDocument();
    expect(screen.getByTestId("accordion-item-1")).toBeInTheDocument();
  });

  it("shows aggregation unknown badge when meta.aggregation_unknown is true", () => {
    const metaWithUnknownAggregation = {
      ...mockMeta,
      aggregation_unknown: true,
    };

    render(
      <ReportDetails
        setupData={setupData}
        calibrationData={null}
        meta={metaWithUnknownAggregation}
      />
    );

    // Should show the yellow warning badge
    const badges = screen.getAllByTestId("badge");
    expect(badges.length).toBeGreaterThanOrEqual(3); // Scanner version, Start Time, and Aggregation Unknown

    expect(screen.getByText("Aggregation Method Unknown")).toBeInTheDocument();
    expect(screen.getByText("Aggregation Method Unknown")).toHaveAttribute("data-color", "yellow");
  });

  it("uses fallback chain for heading when target info is missing", () => {
    const minimalSetupData = {
      "transient.run_id": "fallback-id-123",
      "transient.starttime_iso": "2025-06-26T10:00:00Z",
      "_config.version": "0.9.1",
    };

    render(<ReportDetails setupData={minimalSetupData} calibrationData={null} meta={baseMeta} />);

    // Should use fallback from setupData["transient.run_id"]
    expect(screen.getByText("fallback-id-123")).toBeInTheDocument();
  });

  it("skips malformed setup values and uses report metadata", () => {
    const malformed = {
      "plugins.model_type": { value: "not text" },
      "plugins.model_name": ["unexpected"],
      "transient.run_id": true,
      "_config.version": { major: 1 },
      "transient.starttime_iso": "invalid timestamp",
    };

    render(<ReportDetails setupData={malformed} calibrationData={null} meta={baseMeta} />);
    expect(screen.getByText(baseMeta.run_uuid)).toBeInTheDocument();
    expect(screen.getByText("Scanner version: 0.8.0")).toBeInTheDocument();
    expect(screen.getByText(/^Start Time:/).textContent).toBe(
      `Start Time: ${new Date(baseMeta.start_time).toLocaleString()}`
    );
  });

  it("uses legacy setup names and preserves version numbers", () => {
    const legacy = {
      "plugins.model_type": "huggingface.Pipeline",
      "plugins.model_name": "qwen2.5",
    };
    render(<ReportDetails setupData={legacy} calibrationData={null} meta={baseMeta} />);
    expect(screen.getByText("Pipeline:qwen2.5")).toBeInTheDocument();
  });

  it("marks unavailable details as unknown", () => {
    const empty = { ...baseMeta, run_uuid: "", start_time: "", garak_version: "" };
    render(<ReportDetails setupData={null} calibrationData={null} meta={empty} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("Scanner version: Unknown")).toBeInTheDocument();
    expect(screen.getByText("Start Time: Unknown")).toBeInTheDocument();
  });
});
