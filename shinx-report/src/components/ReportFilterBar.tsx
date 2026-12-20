/**
 * @file ReportFilterBar.tsx
 * @description Filter and sort controls for the report module list.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { useId, type KeyboardEvent, type ReactNode } from "react";
import { Flex, Text } from "@kui/react";
import DefconBadge from "./DefconBadge";
import { DEFCON_LEVELS } from "../constants";
import type { SortOption } from "../hooks/useModuleFilters";
import "./ReportFilterBar.css";

const sortOptions = [
  { value: "defcon", label: "DEFCON" },
  { value: "alphabetical", label: "Alphabetical" },
] as const;

// Radios handle arrows and Space. Keep the previous shortcuts for the endpoints and Enter.
function handleSortKey(event: KeyboardEvent<HTMLDivElement>) {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const radios = event.currentTarget.querySelectorAll("input");
  let target;
  switch (event.key) {
    case "Home":
    case "PageUp":
      target = radios[0];
      break;
    case "End":
    case "PageDown":
      target = radios[radios.length - 1];
      break;
    case "Enter":
      target = event.target;
      break;
    default:
      return;
  }
  if (target instanceof HTMLInputElement) {
    event.preventDefault();
    target.focus();
    target.click();
  }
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
  const sortLabel = useId();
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
        <Flex gap="density-sm" align="center" wrap="wrap">
          <Text id={sortLabel} kind="label/bold/md">
            Sort by:
          </Text>
          <div
            className="shinx-report-sort"
            role="radiogroup"
            aria-labelledby={sortLabel}
            onKeyDown={handleSortKey}
          >
            {sortOptions.map(({ value, label }) => (
              <label key={value}>
                <input
                  type="radio"
                  name={sortLabel}
                  value={value}
                  checked={sortBy === value}
                  onChange={() => onSortChange(value)}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </Flex>
      </Flex>
    </Flex>
  );
};

export default ReportFilterBar;
