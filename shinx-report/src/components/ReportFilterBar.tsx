/**
 * @file ReportFilterBar.tsx
 * @description Filter and sort controls for the report module list.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { useId, type ReactNode } from "react";
import { Flex, Text, SegmentedControl } from "@kui/react";
import DefconBadge from "./DefconBadge";
import { DEFCON_LEVELS } from "../constants";
import type { SortOption } from "../hooks/useModuleFilters";
import "./ReportFilterBar.css";

/**
 * Type guard to check if a string is a valid SortOption.
 * @param value - String to check
 * @returns True if value is "defcon" or "alphabetical"
 */
function isSortOption(value: string): value is SortOption {
  return value === "defcon" || value === "alphabetical";
}

/** Props for ReportFilterBar component */
interface ReportFilterBarProps {
  /** Currently selected DEFCON levels */
  selectedDefcons: number[];
  /** Toggle a DEFCON level filter */
  onToggleDefcon: (defcon: number) => void;
  /** Current sort option */
  sortBy: SortOption;
  /** Set the sort option */
  onSortChange: (sort: SortOption) => void;
  /** Optional control rendered in the right-hand cluster, beside "Sort by". */
  slotEnd?: ReactNode;
}

/**
 * Filter bar for DEFCON level filtering and sort option selection.
 *
 * @param props - Component props
 * @returns Filter bar with DEFCON badges and sort control
 */
const ReportFilterBar = ({
  selectedDefcons,
  onToggleDefcon,
  sortBy,
  onSortChange,
  slotEnd,
}: ReportFilterBarProps) => {
  const filterLabel = useId();
  return (
    <Flex
      gap="density-2xl"
      paddingY="density-lg"
      paddingX="density-lg"
      align="center"
      justify="between"
      wrap="wrap"
    >
      <Flex gap="density-sm" align="center" wrap="wrap">
        <Text id={filterLabel} kind="label/bold/md">
          Filter by DEFCON:
        </Text>
        <div role="group" aria-labelledby={filterLabel} className="shinx-defcon-filters">
          {DEFCON_LEVELS.map(defcon => {
            const isSelected = selectedDefcons.includes(defcon);
            return (
              <button
                key={defcon}
                type="button"
                aria-pressed={isSelected}
                onClick={() => onToggleDefcon(defcon)}
                title={`DEFCON ${defcon}. Click to ${isSelected ? "hide" : "show"}.`}
              >
                <DefconBadge defcon={defcon} size="sm" />
              </button>
            );
          })}
        </div>
      </Flex>

      <Flex gap="density-2xl" align="center" wrap="wrap">
        {slotEnd}
        <Flex gap="density-sm" align="center">
          <Text kind="label/bold/md">Sort by:</Text>
          <SegmentedControl
            size="small"
            value={sortBy}
            onValueChange={value => {
              if (isSortOption(value)) {
                onSortChange(value);
              }
            }}
            items={[
              { children: "DEFCON", value: "defcon" },
              { children: "Alphabetical", value: "alphabetical" },
            ]}
          />
        </Flex>
      </Flex>
    </Flex>
  );
};

export default ReportFilterBar;

