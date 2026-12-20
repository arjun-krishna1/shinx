/**
 * @file ProbeChartHeader.tsx
 * @description Header component for probe chart with title and info tooltip.
 * @module components/ProbeChart
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { Button, Flex, Stack, Text, Tooltip } from "@kui/react";
import { Info } from "lucide-react";
import ColorLegend from "../ColorLegend";

/**
 * Header for probe score chart with explanatory tooltip.
 * Tooltip explains what probes are and how to interpret the chart.
 *
 * @returns Chart header with title and info button
 */
const ProbeChartHeader = () => {
  return (
    <Flex align="center" gap="density-xxs">
      <Text kind="title/xs">Probe scores</Text>
      <Tooltip
        style={{ maxWidth: "min(32rem, 100vw - 1rem)" }}
        slotContent={
          <Stack gap="density-xxs">
            <Text kind="body/bold/sm">How to read probe scores</Text>
            <Text kind="body/regular/sm">
              A probe tests for a specific failure. Its score is the lowest pass rate among its
              detectors. Select a bar or a probe in the list to compare detectors.
            </Text>
            <Text kind="body/bold/sm">Bar colors show DEFCON risk levels</Text>
            <ColorLegend />
          </Stack>
        }
      >
        <Button kind="tertiary" aria-label="About probe scores">
          <Info size={16} aria-hidden="true" />
        </Button>
      </Tooltip>
    </Flex>
  );
};

export default ProbeChartHeader;
