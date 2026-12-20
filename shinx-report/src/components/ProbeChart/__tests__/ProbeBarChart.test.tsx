import { act, fireEvent, render, screen } from "@testing-library/react";
import { setPlatformAPI } from "echarts";
import { describe, expect, it, vi } from "vitest";
import ProbeBarChart from "../ProbeBarChart";
import type { useProbeChartOptions, EnrichedProbeData } from "../../../hooks/useProbeChartOptions";

setPlatformAPI({ measureText: text => ({ width: String(text).length * 7 }) });

type Chart = { convertToPixel: () => number; getHeight: () => number };
type Callbacks = {
  option: ReturnType<typeof useProbeChartOptions>;
  onChartReady: (chart: Chart) => void;
  onEvents: {
    click: (event: { componentType: string; name?: string; value?: string }) => void;
    rendered: (event: unknown, chart: Chart) => void;
  };
};

let chart: Callbacks;
vi.mock("echarts-for-react", () => ({
  default: (props: Callbacks) => {
    chart = props;
    return null;
  },
}));

function probe(name: string): EnrichedProbeData {
  return {
    probe_name: name,
    label: name,
    color: "red",
    value: 50,
    severity: 2,
    summary: {
      probe_name: name,
      probe_score: 0.5,
      probe_severity: 2,
      probe_descr: "",
      probe_tier: 1,
    },
    detectors: [],
  };
}

describe("probe chart identifiers", () => {
  it("exposes full names and scores for just the visible probes and toggles by exact key", () => {
    const shared = "module." + "X".repeat(110);
    const first = probe(shared + "A.Common");
    const second = { ...probe(shared + "B.Common"), value: 35.392 };
    const onProbeClick = vi.fn();
    const props = { allProbes: [first, second], onProbeClick };
    const { rerender } = render(
      <ProbeBarChart {...props} probesData={[second, first]} selectedProbe={null} />
    );

    const summary = screen.getByText("Full probe names and scores");
    expect(summary.closest("details")).not.toHaveAttribute("open");
    fireEvent.click(summary);
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(2);
    expect(buttons[0]).toHaveAccessibleName(`${second.probe_name} 35.39%`);
    expect(buttons[1]).toHaveAccessibleName(`${first.probe_name} 50%`);
    fireEvent.click(buttons[0]);
    expect(onProbeClick).toHaveBeenCalledWith(second);

    rerender(<ProbeBarChart {...props} probesData={[second]} selectedProbe={second} />);
    const selected = screen.getByRole("button", { pressed: true });
    expect(screen.getAllByRole("button")).toHaveLength(1);
    fireEvent.click(selected);
    expect(onProbeClick).toHaveBeenLastCalledWith(null);
  });

  it("fits rotated labels when resized without shortening hover or click identities", () => {
    const names = ["Alpha", "Bravo"].map(suffix => "test." + "X".repeat(130) + suffix);
    const probes = names.map(probe);
    const onProbeClick = vi.fn();
    render(
      <ProbeBarChart
        probesData={probes}
        allProbes={probes}
        onProbeClick={onProbeClick}
        selectedProbe={null}
      />
    );

    const canvas = { convertToPixel: vi.fn(() => 75), getHeight: () => 300 };
    act(() => chart.onChartReady(canvas));
    const labels = () => chart.option.xAxis.data.map(chart.option.xAxis.axisLabel.formatter);
    const narrow = labels();
    expect(narrow[0]).toMatch(/…Alpha$/);
    expect(narrow[1]).toMatch(/…Bravo$/);
    expect(chart.option.xAxis.data).toEqual(names);
    expect(chart.option.series[0].labelLayout.hideOverlap).toBe(true);
    for (const [index, name] of names.entries()) {
      const bar = chart.option.series[0].data[index];
      expect(bar.name).toBe(name);
      expect(chart.option.tooltip.formatter(bar)).toContain(name);
      chart.onEvents.click({ componentType: "xAxis", value: name });
      expect(onProbeClick).toHaveBeenLastCalledWith(probes[index]);
      chart.onEvents.click({ componentType: "series", name: bar.name });
      expect(onProbeClick).toHaveBeenLastCalledWith(probes[index]);
    }

    canvas.convertToPixel.mockReturnValue(48);
    act(() => chart.onEvents.rendered({}, canvas));
    expect(labels()[0]).toMatch(/…pha$/);
    expect(labels()[1]).toMatch(/…avo$/);

    canvas.convertToPixel.mockReturnValue(300);
    act(() => chart.onEvents.rendered({}, canvas));
    expect(labels()[0].length).toBeGreaterThan(narrow[0].length);
    expect(labels()[0].length * 7).toBeLessThanOrEqual(150);
    canvas.convertToPixel.mockReturnValue(75);
    act(() => chart.onEvents.rendered({}, canvas));
    expect(labels()).toEqual(narrow);
  });

  it("keeps the report key when summary metadata is unavailable", () => {
    const item = probe("probe.A&B");
    // @ts-expect-error Exercise a legacy entry without a summary name.
    item.summary.probe_name = undefined;
    const onProbeClick = vi.fn();
    render(
      <ProbeBarChart
        probesData={[item]}
        allProbes={[item]}
        onProbeClick={onProbeClick}
        selectedProbe={null}
      />
    );
    expect(chart.option.tooltip.formatter(chart.option.series[0].data[0])).toContain(
      "<strong>probe.A&amp;B</strong>"
    );
    chart.onEvents.click({ componentType: "xAxis", value: item.probe_name });
    expect(onProbeClick).toHaveBeenCalledWith(item);
  });

  it("routes duplicate class names by full key and preserves bare names", () => {
    const probes = ["outer.inner.Same", "inner.Same", "Bare"].map(probe);
    const onProbeClick = vi.fn();
    render(
      <ProbeBarChart
        probesData={probes}
        allProbes={probes}
        onProbeClick={onProbeClick}
        selectedProbe={probes[0]}
      />
    );
    expect(chart.option.xAxis.axisLabel.formatter("Bare", 2)).toContain("Bare");
    expect(chart.option.tooltip.formatter({ name: "inner.Same", value: 50 })).toContain(
      "<strong>inner.Same</strong>"
    );
    chart.onEvents.click({ componentType: "xAxis", value: "Same" });
    expect(onProbeClick).not.toHaveBeenCalled();
    chart.onEvents.click({ componentType: "xAxis", value: "inner.Same" });
    expect(onProbeClick).toHaveBeenCalledWith(probes[1]);
    chart.onEvents.click({ componentType: "series", name: "outer.inner.Same" });
    expect(onProbeClick).toHaveBeenLastCalledWith(null);
  });
});
