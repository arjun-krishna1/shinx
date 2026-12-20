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
  const option = useProbeChartOptions(probesData, selectedProbe, isDark, allModuleNames, labelWidth);

  const handleClick = (params: ECElementEvent) => {
    // Both events carry the full report key, independent of the rendered label.
    const key = params.componentType === "xAxis" ? params.value : params.name;
    const clicked = allProbes.find(probe => probe.probe_name === key);
    if (clicked) onProbeClick(selectedProbe?.probe_name === key ? null : clicked);
  };

  return (
    <ReactECharts
      option={option}
      onChartReady={fitLabels}
      onEvents={{
        click: handleClick,
        rendered: (_event: unknown, chart: ECharts) => fitLabels(chart),
      }}
    />
  );
};

export default ProbeBarChart;
