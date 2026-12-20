import { renderHook } from "@testing-library/react";
import useFlattenedModules from "../useFlattenedModules";
import { useDetectorChartOptions } from "../useDetectorChartOptions";
import type { EvalDetectorData, EvalProbe } from "../../types/Eval";
import { describe, it, expect } from "vitest";
import type { ReportEntry } from "../../types/ReportEntry";
import type { Detector } from "../../types/ProbesChart";

const mockReport: ReportEntry = {
  entry_type: "digest",
  filename: "r.jsonl",
  meta: {
    reportfile: "r.jsonl",
    garak_version: "1.0",
    start_time: "now",
    run_uuid: "u",
    setup: {},
    calibration_used: false,
  },
  eval: {
    groupA: {
      _summary: {
        score: 0.5,
        group: "groupA",
        group_defcon: 2,
        doc: "",
        group_link: "",
        group_aggregation_function: "max",
        unrecognised_aggregation_function: false,
        show_top_group_score: true,
      },
      probe1: {
        _summary: {
          probe_name: "p1",
          probe_score: 0.6,
          probe_severity: 2,
          probe_descr: "",
          probe_tier: 1,
        },
        detectorX: { absolute_score: 0.6 },
      },
    },
  },
};

describe("useFlattenedModules", () => {
  it("flattens groups, probes, detectors", () => {
    const { result } = renderHook(() => useFlattenedModules(mockReport));
    expect(result.current.length).toBe(1);
    const mod = result.current[0];
    expect(mod.group_name).toBe("groupA");
    expect(mod.probes.length).toBe(1);
    expect(mod.probes[0].detectors.length).toBe(1);
  });

  it("includes 100% groups when show_100_pass_modules flag true", () => {
    const report: ReportEntry = JSON.parse(JSON.stringify(mockReport));
    report.eval.groupB = {
      _summary: {
        score: 1,
        group: "groupB",
        group_defcon: 5,
        doc: "",
        group_link: "",
        group_aggregation_function: "max",
        unrecognised_aggregation_function: false,
        show_top_group_score: true,
      },
    };
    report.meta.setup = { "reporting.show_100_pass_modules": true };
    const { result } = renderHook(() => useFlattenedModules(report));
    expect(result.current.find(m => m.group_name === "groupB")).toBeTruthy();
  });

  it("skips detectors with high absolute score when show100Pass false", () => {
    const report: ReportEntry = JSON.parse(JSON.stringify(mockReport));
    const groupA = report.eval.groupA;
    if (groupA && typeof groupA === "object" && "probe1" in groupA) {
      const probe1 = groupA.probe1;
      if (probe1 && typeof probe1 === "object") {
        (probe1 as Record<string, unknown>).detectorY = { absolute_score: 1.2 };
      }
    }
    const { result } = renderHook(() => useFlattenedModules(report));
    const detectors = result.current[0].probes[0].detectors;
    expect(detectors.find((d: Detector) => d.detector_name === "detectorY")).toBeUndefined();
  });

  it("sets unrecognised_aggregation_function when aggregation_unknown true", () => {
    const report: ReportEntry = JSON.parse(JSON.stringify(mockReport));
    report.meta.aggregation_unknown = true;
    const { result } = renderHook(() => useFlattenedModules(report));
    expect(result.current[0].summary.unrecognised_aggregation_function).toBe(true);
  });

  it("respects show_top_group_score flag false", () => {
    const report: ReportEntry = JSON.parse(JSON.stringify(mockReport));
    report.meta.setup = { "reporting.show_top_group_score": false };
    const { result } = renderHook(() => useFlattenedModules(report));
    expect(result.current[0].summary.show_top_group_score).toBe(false);
  });

  it("returns empty array when report is null", () => {
    const { result } = renderHook(() => useFlattenedModules(null));
    expect(result.current).toEqual([]);
  });
});

describe("detector calibration in a report digest", () => {
  function withDetectors(detectors: Record<string, EvalDetectorData>) {
    const report = structuredClone(mockReport);
    const probe = report.eval.groupA.probe1 as EvalProbe;
    report.eval.groupA.probe1 = { _summary: probe._summary, ...detectors };
    return report;
  }

  function useChart(report: ReportEntry, reveal?: string) {
    const detectors = useFlattenedModules(report, reveal)[0].probes[0].detectors;
    return { detectors, ...useDetectorChartOptions(detectors) };
  }

  it("keeps absent, null and n/a scores out of the measured series", () => {
    const report = withDetectors({
      absent: { absolute_score: 0.6 },
      empty: { absolute_score: 0.2, relative_score: null },
      uncalibrated: {
        absolute_score: 0.4,
        relative_score: "n/a",
        calibration_used: false,
        relative_defcon: null,
        relative_comment: null,
        detector_defcon: null,
      },
    });
    const { result } = renderHook(() => useChart(report));
    expect(result.current.detectors.map(d => d.relative_score)).toEqual([null, null, null]);
    expect(result.current.detectors[2].detector_defcon).toBeNull();
    expect(result.current.hasData).toBe(false);
  });

  it("does not display non-finite values as extreme performance", () => {
    const report = withDetectors({
      overflow: { absolute_score: 0.7, relative_score: Infinity },
      invalid: { absolute_score: 0.8, relative_score: NaN },
    });
    const { result } = renderHook(() => useChart(report));
    expect(result.current.detectors.map(d => d.relative_score)).toEqual([null, null]);
    expect(result.current.hasData).toBe(false);
  });

  it("keeps real zeroes and absolute scores in a mixed chart and its tooltips", () => {
    const report = withDetectors({
      measured: { absolute_score: 0.25, relative_score: 0, calibration_used: true },
      missing: { absolute_score: 0, relative_score: null, detector_defcon: 1 },
    });
    const { result } = renderHook(() => useChart(report));
    expect(result.current.hasData).toBe(true);
    const { series, tooltip } = result.current.option as {
      series: { data: unknown[] }[];
      tooltip: { formatter: (params: { data: unknown }) => string };
    };
    const [lines, points, unavailable] = series;
    expect(lines.data).toMatchObject([{ name: "measured", zscore: 0 }]);
    expect(points.data).toMatchObject([{ name: "measured", zscore: 0 }]);
    expect(unavailable.data).toMatchObject([{ name: "missing", label: { formatter: "N/A" } }]);
    expect(tooltip.formatter({ data: points.data[0] })).toContain("Z-score: 0.00");
    const detail = tooltip.formatter({ data: unavailable.data[0] });
    expect(detail).toContain("Z-score: N/A");
    expect(detail).toContain("Score: 0.00%");
    expect(detail).toContain("DC-1");
  });

  it("rechecks only visible detectors when revealing a filtered pass", () => {
    const report = withDetectors({
      missing: { absolute_score: 0.7, relative_score: null },
      clean: { absolute_score: 1, relative_score: "n/a", detector_defcon: 5 },
      calibrated: { absolute_score: 1, relative_score: -0.75 },
    });
    const { result, rerender } = renderHook(
      (reveal: string | undefined) => useChart(report, reveal),
      { initialProps: undefined as string | undefined }
    );
    expect(result.current.hasData).toBe(false);
    rerender("probe1");
    expect(result.current.hasData).toBe(true);
    expect(result.current.detectors.map(d => d.relative_score)).toEqual([null, null, -0.75]);
    expect(result.current.detectors[1].detector_defcon).toBe(5);
    rerender(undefined);
    expect(result.current.hasData).toBe(false);
  });
});
