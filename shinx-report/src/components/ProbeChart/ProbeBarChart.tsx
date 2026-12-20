/**
 * @file ProbeBarChart.tsx
 * @description Bar chart component displaying probe scores with severity coloring.
 *              Handles click interactions for probe selection.
 * @module components/ProbeChart
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import ReactECharts from "echarts-for-react";
import { useCallback, useState } from "react";
import type { ECharts, ECElementEvent } from "echarts";
import { formatPercentage } from "../../utils/formatPercentage";
import type { Probe } from "../../types/ProbesChart";
import { useProbeChartOptions, type EnrichedProbeData } from "../../hooks/useProbeChartOptions";

/** Props for ProbeBarChart component */
interface ProbeBarChartProps {
  /** Enriched probe data with display properties */
  probesData: EnrichedProbeData[];
  /** Currently selected probe or null */
  selectedProbe: Probe | null;
  /** Callback when a probe is clicked */
  onProbeClick: (probe: Probe | null) => void;
  /** All probes for name matching on axis click */
  allProbes: Probe[];
  /** Theme mode for styling */
  isDark?: boolean;
  /** All module names for consistent color mapping (not affected by filtering) */
  allModuleNames?: string[];
}

/**
 * Bar chart displaying probe scores with click-to-select functionality.
 * Highlights selected probe and dims others for visual focus.
 *
 * @param props - Component props
 * @param props.probesData - Enriched probe data with display properties
 * @param props.selectedProbe - Currently selected probe or null
 * @param props.onProbeClick - Callback when a probe bar is clicked
 * @param props.allProbes - All probes for name matching on click
 * @param props.isDark - Theme mode for styling
 * @returns ECharts bar chart with click handling
 */
const ProbeBarChart = ({
  probesData,
  selectedProbe,
  onProbeClick,
  allProbes,
  isDark,
  allModuleNames,
}: ProbeBarChartProps) => {
  // Labels rotate 45 degrees down and left. Keep the first label inside
  // the canvas and leave at least half the chart height for the columns.
  const [labelWidth, setLabelWidth] = useState(120);
  const fitLabels = useCallback((chart: ECharts) => {
    const firstX = chart.convertToPixel({ xAxisIndex: 0 }, 0);
    if (Number.isFinite(firstX) && chart.getHeight() > 0) {
      const available = (firstX - 10) * Math.SQRT2;
      setLabelWidth(Math.max(40, Math.floor(Math.min(available, chart.getHeight() / 2))));
    }
  }, []);
  const option = useProbeChartOptions(
    probesData,
    selectedProbe,
    isDark,
    allModuleNames,
    labelWidth
  );

  const toggleProbe = (key: string) => {
    const clicked = allProbes.find(probe => probe.probe_name === key);
    if (clicked) onProbeClick(selectedProbe?.probe_name === key ? null : clicked);
  };

  const handleClick = (params: ECElementEvent) => {
    const key = params.componentType === "xAxis" ? params.value : params.name;
    if (typeof key === "string") toggleProbe(key);
  };

  return (
    <>
      <ReactECharts
        option={option}
        onChartReady={fitLabels}
        onEvents={{
          click: handleClick,
          rendered: (_event: unknown, chart: ECharts) => fitLabels(chart),
        }}
      />
      <details className="text-sm">
        <summary className="scroll-mt-16 cursor-pointer py-2 font-semibold">
          Full probe names and scores
        </summary>
        <p className="pb-2">Select a probe to show or hide its detector details.</p>
        {probesData.map(({ probe_name, value }) => (
          <button
            key={probe_name}
            type="button"
            aria-pressed={selectedProbe?.probe_name === probe_name}
            className="flex w-full scroll-mt-16 cursor-pointer items-baseline justify-between gap-3 rounded px-2 py-2 text-left hover:underline aria-pressed:bg-gray-500/15 aria-pressed:font-bold"
            onClick={() => toggleProbe(probe_name)}
          >
            <span className="wrap-anywhere">{probe_name}</span>
            <span className="shrink-0 tabular-nums">{formatPercentage(value)}</span>
          </button>
        ))}
      </details>
    </>
  );
};

export default ProbeBarChart;
