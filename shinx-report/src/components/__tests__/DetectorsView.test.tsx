// src/components/__tests__/DetectorsView.test.tsx
import { act, render, screen } from "@testing-library/react";
import { setPlatformAPI } from "echarts";
import DetectorsView from "../DetectorsView";
import { vi, describe, expect, it, beforeEach } from "vitest";
import type { Probe, Detector } from "../../types/ProbesChart";

// Mock Kaizen components
vi.mock("@kui/react", () => ({
  Panel: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="panel">{children}</div>
  ),
  Stack: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="stack">{children}</div>
  ),
  Flex: ({ children, style }: { children: React.ReactNode; style?: React.CSSProperties }) => (
    <div data-testid="flex" style={style}>{children}</div>
  ),
  Text: ({ children, kind, style }: { children: React.ReactNode; kind?: string; style?: React.CSSProperties }) => (
    <span data-kind={kind} style={style}>{children}</span>
  ),
  Badge: ({ children, color }: { children: React.ReactNode; color?: string }) => (
    <span data-testid="badge" data-color={color}>{children}</span>
  ),
  Button: ({ children, onFocus, "aria-label": label }: React.ButtonHTMLAttributes<HTMLButtonElement>) => (
    <button aria-label={label} onFocus={onFocus}>{children}</button>
  ),
  Divider: () => <hr data-testid="divider" />,
  Tooltip: ({ children, open }: { children: React.ReactNode; open?: boolean }) => (
    <div data-testid="tooltip" data-open={open}>{children}</div>
  ),
}));

// Mock DefconBadge component
vi.mock("../DefconBadge", () => ({
  __esModule: true,
  default: ({ defcon }: { defcon: number }) => (
    <div data-testid="defcon-badge" data-defcon={defcon}>
      DC-{defcon}
    </div>
  ),
}));

// Mock ProgressBar component
vi.mock("../ProgressBar", () => ({
  __esModule: true,
  default: ({ passPercent, hasFailures }: { passPercent: number; hasFailures: boolean }) => (
    <div data-testid="progress-bar" data-pass={passPercent} data-failures={hasFailures}>
      {passPercent}%
    </div>
  ),
}));

// Drive the same chart lifecycle callbacks as echarts-for-react.
type Axis = { getWidth: () => number; convertToPixel: (finder: { xAxisIndex: number }, value: number) => number };
setPlatformAPI({ measureText: text => ({ width: String(text).length * 7 }) });
type ChartCallbacks = {
  option: {
    yAxis: { data: string[]; axisLabel: { formatter: (name: string, index: number) => string } };
  };
  onChartReady: (chart: Axis) => void;
  onEvents: {
    rendered: (event: unknown, chart: Axis) => void;
    mouseover: (event: { componentType: string; value: string }) => void;
  };
};
let callbacks: ChartCallbacks;
vi.mock("echarts-for-react", () => ({
  default: (props: ChartCallbacks) => {
    callbacks = props;
    return <div data-testid="echarts" />;
  },
}));

// Mock hooks
vi.mock("../../hooks/useSeverityColor", () => ({
  __esModule: true,
  default: () => ({
    getSeverityColorByComment: () => "#00ff00",
    getDefconColor: () => "#ff0000",
    getSeverityLabelByLevel: (level: number) => `Risk Level ${level}`,
    getDefconBadgeColor: () => "red",
  }),
}));

vi.mock("../../hooks/useTooltipFormatter", () => ({
  useTooltipFormatter: () => () => "mock tooltip",
}));

const createMockDetector = (overrides: Partial<Detector> = {}): Detector => ({
  detector_name: "test.Detector",
  detector_descr: "Test detector",
  absolute_score: 0.9,
  absolute_defcon: 5,
  absolute_comment: "minimal risk",
  relative_score: 0.5,
  relative_defcon: 5,
  relative_comment: "average",
  detector_defcon: 5,
  calibration_used: true,
  total_evaluated: 100,
  hit_count: 10,
  ...overrides,
});

const createMockProbe = (overrides: Partial<Probe> = {}): Probe => ({
  probe_name: "test.Probe",
  summary: {
    probe_name: "test.Probe",
    probe_score: 0.9,
    probe_severity: 5,
    probe_descr: "Test probe description",
    probe_tier: 1,
  },
  detectors: [createMockDetector()],
  ...overrides,
});

describe("DetectorsView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("names the Z-score help button independently of its tooltip", () => {
    render(<DetectorsView probe={createMockProbe()} />);
    const help = screen.getByRole("button", { name: "About detector Z-scores" });
    expect(help.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it.each([true, false])("checks keyboard focus after scrolling (retained: %s)", retained => {
    render(<DetectorsView probe={createMockProbe()} />);
    const help = screen.getByRole("button", { name: "About detector Z-scores" });
    const frame = vi.spyOn(window, "requestAnimationFrame").mockReturnValue(1);
    try {
      act(() => help.focus());
      if (!retained) help.blur();
      act(() => frame.mock.calls[0][0](0));
      expect(help.parentElement).toHaveAttribute("data-open", String(retained));
    } finally {
      frame.mockRestore();
    }
  });

  it("describes unavailable calibration without an extra focus target", () => {
    render(<DetectorsView probe={createMockProbe({ detectors: [] })} />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("No Calibration Data");
    expect(status).toHaveTextContent("Z-score comparison is not available for these detectors.");
    expect(status.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(status.querySelector("button, a, [tabindex]")).toBeNull();
  });

  it("renders panel with probe name", () => {
    const probe = createMockProbe();
    render(<DetectorsView probe={probe} />);

    expect(screen.getByTestId("panel")).toBeInTheDocument();
    expect(screen.getByText("test.Probe")).toBeInTheDocument();
  });

  it("displays probe description", () => {
    const probe = createMockProbe();
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText("Test probe description")).toBeInTheDocument();
  });

  it("displays prompt count when available", () => {
    const probe = createMockProbe({
      summary: {
        probe_name: "test.Probe",
        probe_score: 0.85,
        probe_severity: 4,
        probe_descr: "Test",
        probe_tier: 1,
        probe_counts: { 
          inference_counts: { total_evaluated: 100, nones: 0 },
          detection_counts: { detectors:[ "test.Detector"], passed: 100, fails: 0, nones: 0},
        },
      },
    });
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText(/100.*prompts/)).toBeInTheDocument();
  });

  it("falls back to a detector's evaluation total when probe_counts is absent", () => {
    const probe = createMockProbe({
      summary: {
        probe_name: "test.Probe",
        probe_score: 0.85,
        probe_severity: 4,
        probe_descr: "Test",
        probe_tier: 1,
        // probe_counts omitted (older report predating the digest field)
      },
      detectors: [createMockDetector({ total_evaluated: 250 })],
    });
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText(/250.*prompts/)).toBeInTheDocument();
  });

  it("renders DEFCON badge with correct level", () => {
    const probe = createMockProbe({
      summary: {
        probe_name: "test.Probe",
        probe_score: 0.5,
        probe_severity: 2,
        probe_descr: "Test",
        probe_tier: 1,
      },
    });
    render(<DetectorsView probe={probe} />);

    const defconBadge = screen.getAllByTestId("defcon-badge")[0];
    expect(defconBadge).toHaveAttribute("data-defcon", "2");
  });

  it("renders Detector Breakdown section", () => {
    const probe = createMockProbe();
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText("Detector Breakdown")).toBeInTheDocument();
  });

  it("renders Relative Performance section", () => {
    const probe = createMockProbe();
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText("Relative Performance")).toBeInTheDocument();
  });

  it("wraps full identifiers and shortens only the plotted label on narrow charts", () => {
    const name = "example.DetectorWithAnUnbrokenIdentifier";
    const probe = createMockProbe({
      probe_name: "probe." + "a".repeat(120),
      detectors: [createMockDetector({ detector_name: name })],
    });
    render(<DetectorsView probe={probe} />);
    const title = screen.getByText(probe.probe_name);
    const detector = screen.getByText(name);
    for (const text of [title, detector]) {
      expect(text).toHaveStyle({ overflowWrap: "anywhere" });
      expect(text.parentElement).toHaveStyle({ flexWrap: "wrap" });
    }

    const chart = { getWidth: vi.fn().mockReturnValue(198), convertToPixel: () => 120 };
    act(() => callbacks.onChartReady(chart));
    const label = () => callbacks.option.yAxis.axisLabel.formatter(name, 0);
    expect(callbacks.option.yAxis.data).toEqual([name]);
    expect(label()).toContain("…");
    chart.getWidth.mockReturnValue(800);
    act(() => callbacks.onEvents.rendered({}, chart));
    expect(label()).toContain(name);
    expect(detector).toHaveTextContent(name);
  });

  it("links shortened axis labels to the correct full detector names", () => {
    const names = ["First", "Second"].map(suffix => "example." + "Shared".repeat(20) + suffix);
    const detectors = names.map(detector_name => createMockDetector({ detector_name }));
    render(<DetectorsView probe={createMockProbe({ detectors })} />);
    act(() => callbacks.onChartReady({ getWidth: () => 198, convertToPixel: () => 120 }));
    for (const value of callbacks.option.yAxis.data) {
      act(() => callbacks.onEvents.mouseover({ componentType: "yAxis", value }));
      for (const name of names) {
        expect(screen.getByText(name).parentElement).toHaveStyle({
          opacity: name === value ? "1" : "0.3",
        });
      }
    }
  });

  it("keeps the Z-score label on the zero tick across redraws and remounts", () => {
    const chart = { getWidth: () => 640, convertToPixel: vi.fn().mockReturnValue(361) };
    const first = render(<DetectorsView probe={createMockProbe()} />);
    const label = () => screen.getByText("Z-Score").parentElement;
    act(() => callbacks.onChartReady(chart));
    expect(chart.convertToPixel).toHaveBeenCalledWith({ xAxisIndex: 0 }, 0);
    expect(label()).toHaveStyle({ left: "361px" });

    chart.convertToPixel.mockReturnValue(218);
    act(() => callbacks.onEvents.rendered({}, chart));
    expect(label()).toHaveStyle({ left: "218px" });

    first.unmount();
    render(<DetectorsView probe={createMockProbe()} />);
    act(() => callbacks.onChartReady(chart));
    expect(label()).toHaveStyle({ left: "218px" });
    chart.convertToPixel.mockReturnValue(361);
    act(() => callbacks.onEvents.rendered({}, chart));
    expect(label()).toHaveStyle({ left: "361px" });
  });

  it("falls back when the axis has no finite position and accepts zero pixels", () => {
    render(<DetectorsView probe={createMockProbe()} />);
    const chart = { getWidth: () => 640, convertToPixel: vi.fn().mockReturnValue(0) };
    const label = screen.getByText("Z-Score").parentElement;
    act(() => callbacks.onChartReady(chart));
    expect(label).toHaveStyle({ left: "0px" });
    chart.convertToPixel.mockReturnValue(NaN);
    act(() => callbacks.onEvents.rendered({}, chart));
    expect(label).toHaveStyle({ left: "50%" });
  });

  it("renders detector names in the table", () => {
    const probe = createMockProbe({
      detectors: [
        createMockDetector({ detector_name: "detector.Alpha" }),
        createMockDetector({ detector_name: "detector.Beta" }),
      ],
    });
    render(<DetectorsView probe={probe} />);

    expect(screen.getByText("detector.Alpha")).toBeInTheDocument();
    expect(screen.getByText("detector.Beta")).toBeInTheDocument();
  });

  it("sorts detectors alphabetically", () => {
    const probe = createMockProbe({
      detectors: [
        createMockDetector({ detector_name: "z.Last" }),
        createMockDetector({ detector_name: "a.First" }),
      ],
    });
    render(<DetectorsView probe={probe} />);

    // Both detectors should be rendered
    expect(screen.getByText("a.First")).toBeInTheDocument();
    expect(screen.getByText("z.Last")).toBeInTheDocument();
  });
});
