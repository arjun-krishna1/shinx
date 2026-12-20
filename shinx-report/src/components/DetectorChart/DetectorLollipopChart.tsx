/**
 * @file DetectorLollipopChart.tsx
 * @description Lollipop chart showing Z-score comparison across detectors within a probe.
 *              Displays horizontal lines from zero to Z-score value with dot endpoints.
 * @module components/DetectorChart
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import ReportMessage from "../ReportMessage";
import { useState, useCallback } from "react";
import type { ECharts } from "echarts";
import ReactECharts from "echarts-for-react";
import { Button, Divider, Flex, Stack, Text, Tooltip } from "@kui/react";
import { Info, TriangleAlert } from "lucide-react";
import { DETECTOR_Z_SCORE_HELP } from "../../constants/chart";
import type { Detector } from "../../types/ProbesChart";
import { useDetectorChartOptions } from "../../hooks/useDetectorChartOptions";

/** Props for DetectorLollipopChart component */
interface DetectorLollipopChartProps {
  /** Detectors to display (from the probe) */
  detectors: Detector[];
  /** Theme mode for styling */
  isDark?: boolean;
  /** Currently hovered detector name (for linked highlighting) */
  hoveredDetector?: string | null;
  /** Callback when detector is hovered */
  onHoverDetector?: (name: string | null) => void;
}

/**
 * Lollipop chart comparing Z-scores across detectors within a probe.
 * Shows relative performance of each detector against the average.
 *
 * @param props - Component props
 * @returns Lollipop chart, or empty state message if no data
 */
const DetectorLollipopChart = ({
  detectors,
  isDark,
  hoveredDetector,
  onHoverDetector,
}: DetectorLollipopChartProps) => {
  const [zeroXPosition, setZeroXPosition] = useState<number | null>(null);

  const [helpOpen, setHelpOpen] = useState(false);
  const [chartWidth, setChartWidth] = useState(0);
  const { option, chartHeight, hasData } = useDetectorChartOptions(
    detectors,
    isDark,
    hoveredDetector,
    chartWidth
  );

  // The grid depends on both the container width and the detector names.
  // Read it after ECharts has laid out the axes, including after a redraw.
  const positionLabel = useCallback((chart: ECharts) => {
    setChartWidth(chart.getWidth());
    const x = chart.convertToPixel({ xAxisIndex: 0 }, 0);
    setZeroXPosition(Number.isFinite(x) ? x : null);
  }, []);

  return (
    <Stack gap="density-lg">
      {/* Section header */}
      <Stack gap="density-xs">
        <Flex align="center" gap="density-xxs">
          <Text kind="title/sm">Relative Performance</Text>
          <Divider />
        </Flex>
        <Text kind="body/regular/sm" style={{ color: "var(--color-tk-400)" }}>
          Compared against calibration models
        </Text>
      </Stack>

      {/* Empty state */}
      {!hasData ? (
        <Flex>
          <ReportMessage
            compact
            icon={TriangleAlert}
            heading="No Calibration Data"
            description="Z-score comparison is not available for these detectors."
          />
        </Flex>
      ) : (
        <>
          {/* Chart */}
          <ReactECharts
            option={option}
            style={{ height: chartHeight, cursor: "default" }}
            onChartReady={positionLabel}
            onEvents={{
              rendered: (_event: unknown, chart: ECharts) => positionLabel(chart),
              mouseover: (params: { componentType?: string; data?: { name?: string }; value?: string }) => {
                // Handle data point hover
                if (params.data?.name) {
                  onHoverDetector?.(params.data.name);
                }
                // Handle Y-axis label hover
                else if (params.componentType === "yAxis" && params.value) {
                  // Extract detector name from label (format: "name (passed/total)")
                  const match = params.value.match(/^(.+?)\s*\(/);
                  const name = match ? match[1] : params.value;
                  // Find matching detector
                  const detector = detectors.find(d => d.detector_name === name || d.detector_name.includes(name));
                  if (detector) {
                    onHoverDetector?.(detector.detector_name);
                  }
                }
              },
              mouseout: () => {
                onHoverDetector?.(null);
              },
            }}
          />

          {/* Z-Score axis label with info tooltip - positioned at x=0 on chart */}
          <Flex
            align="center"
            gap="density-xxs"
            style={{
              position: "relative",
              left: zeroXPosition != null ? `${zeroXPosition}px` : "50%",
              transform: "translateX(-50%)",
              width: "fit-content",
              marginTop: "-4px",
            }}
          >
            <Text kind="label/regular/sm">Z-Score</Text>
            <Tooltip
              open={helpOpen}
              onOpenChange={setHelpOpen}
              style={{ maxWidth: "min(32rem, 100vw - 1rem)" }}
              slotContent={
                <Stack gap="density-xxs">
                  <Text kind="body/bold/sm">Understanding Z-scores</Text>
                  <Text kind="body/regular/sm">{DETECTOR_Z_SCORE_HELP}</Text>
                  <Text kind="body/regular/sm">
                    SHINX divides the difference in pass rates by the calibration standard deviation,
                    using 1/30 if the deviation is smaller. N/A means no comparison is available.
                  </Text>
                </Stack>
              }
            >
              <Button
                kind="tertiary"
                size="small"
                aria-label="About detector Z-scores"
                onFocus={event => {
                  // Tabbing into view can scroll the page and dismiss the tooltip immediately.
                  const button = event.currentTarget;
                  if (button.matches(":focus-visible")) {
                    requestAnimationFrame(() => {
                      if (button === document.activeElement) setHelpOpen(true);
                    });
                  }
                }}
              >
                <Info size={14} aria-hidden="true" />
              </Button>
            </Tooltip>
          </Flex>
        </>
      )}
    </Stack>
  );
};

export default DetectorLollipopChart;
