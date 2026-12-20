/**
 * @file SummaryStatsCard.tsx
 * @description Security status notification card showing overall report health.
 *              Displays DEFCON breakdown and highlights critical/high-risk modules.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { CircleAlert, CircleCheck, Info, TriangleAlert } from "lucide-react";
import { useId, useMemo } from "react";
import DefconBadge from "./DefconBadge";
import type { ModuleData } from "../types/Module";
import { Flex, Text, Stack } from "@kui/react";
import "./SummaryStatsCard.css";

const statusIcons = {
  error: CircleAlert,
  warning: TriangleAlert,
  info: Info,
  success: CircleCheck,
};

/** Props for SummaryStatsCard component */
interface SummaryStatsCardProps {
  modules: ModuleData[];
}

/**
 * Summary notification card showing overall security status.
 * Calculates alert level based on module DEFCON distribution.
 *
 * @param props - Component props
 * @param props.modules - Array of module data to summarize
 * @returns Status notification with risk breakdown
 */
const SummaryStatsCard = ({ modules }: SummaryStatsCardProps) => {
  const headingId = useId();
  const { critical, poor, concerning, status } = useMemo(() => {
    const concerning = modules.filter(m => m.summary.group_defcon <= 2).length;
    const critical = modules.filter(m => m.summary.group_defcon === 1).length;
    const poor = modules.filter(m => m.summary.group_defcon === 2).length;
    const needsAttention = modules.filter(m => m.summary.group_defcon <= 3).length;
    const status = critical
      ? "error"
      : poor
        ? "warning"
        : needsAttention > modules.length / 2
          ? "info"
          : "success";
    return { critical, poor, concerning, status } as const;
  }, [modules]);

  if (!modules.length) return null;

  const Icon = statusIcons[status];
  return (
    <section className="shinx-security-summary" data-status={status} aria-labelledby={headingId}>
      <Icon size={16} aria-hidden="true" />
      <div>
        <h2 id={headingId}>Module Security Status</h2>
        <Stack gap="density-lg">
          <Text kind="title/md">
            {concerning}/{modules.length} modules are below DC-3
          </Text>
          <Text kind="body/regular/sm">Based on module aggregate scores.</Text>
        </Stack>
      </div>
      {(critical > 0 || poor > 0) && (
        <Flex className="col-span-full" justify="end" gap="density-xl" wrap="wrap">
          {critical > 0 && (
            <Flex align="center" gap="density-sm">
              <DefconBadge defcon={1} size="sm" />
              <Text kind="body/bold/sm">{critical} Critical Risk</Text>
            </Flex>
          )}
          {poor > 0 && (
            <Flex align="center" gap="density-sm">
              <DefconBadge defcon={2} size="sm" />
              <Text kind="body/bold/sm">{poor} Very High Risk</Text>
            </Flex>
          )}
        </Flex>
      )}
    </section>
  );
};

export default SummaryStatsCard;
