/**
 * @file ModuleAccordion.tsx
 * @description Accordion component displaying module list with expandable probe charts.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { type KeyboardEvent, useId, useState } from "react";
import "./ModuleAccordion.css";
import { Badge, Stack, Text, Tooltip } from "@kui/react";
import ErrorBoundary from "./ErrorBoundary";
import ProbesChart from "./ProbesChart";
import useSeverityColor from "../hooks/useSeverityColor";
import type { ModuleData } from "../types/Module";
import type { Probe } from "../types/ProbesChart";

/** Props for ModuleAccordion component */
interface ModuleAccordionProps {
  /** Modules to display in accordion */
  modules: ModuleData[];
  /** Unique key for accordion reset (e.g., report UUID) */
  accordionKey: string;
  /** Whether dark theme is active */
  isDark: boolean;
  /** Probe to open when navigating from the technique/intent details. */
  initialProbe?: Probe;
}

/** Format aggregation function name for display */
const formatAggregation = (fn: string | undefined): string => {
  if (!fn) return "Score";
  const formatted = fn.replace(/_/g, " ");
  return formatted.charAt(0).toUpperCase() + formatted.slice(1);
};

/**
 * Accordion displaying modules with expandable probe charts.
 * Shows module score, DEFCON level, and description in trigger.
 *
 * @param props - Component props
 * @returns Accordion with module list and expandable charts
 */
const ModuleAccordion = ({ modules, accordionKey, isDark, initialProbe }: ModuleAccordionProps) => {
  const [selectedProbe, setSelectedProbe] = useState<Probe | null>(initialProbe ?? null);
  const [openAccordionValue, setOpenAccordionValue] = useState(
    () =>
      modules.find(module => module.probes?.some(probe => probe === initialProbe))?.group_name ??
      null
  );
  const { getDefconBadgeColor } = useSeverityColor();

  const listId = useId();

  function moveFocus(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const count = modules.length;
    const destinations = {
      ArrowDown: (index + 1) % count,
      ArrowUp: (index + count - 1) % count,
      Home: 0,
      End: count - 1,
    };
    const destination = Object.entries(destinations).find(([key]) => key === event.key);
    if (!destination) return;
    event.preventDefault();
    document.getElementById(`${listId}-toggle-${destination[1]}`)?.focus();
  }

  return (
    <div className="shinx-modules" role="group" aria-label="Report modules">
      {modules.map((module, index) => {
        const expanded = module.group_name === openAccordionValue;
        const toggleId = `${listId}-toggle-${index}`;
        const panelId = `${listId}-panel-${index}`;
        return (
          <div key={module.group_name} className="shinx-module">
            <div className="shinx-module-summary">
              <h3>
                <button
                  id={toggleId}
                  className="shinx-module-toggle"
                  type="button"
                  aria-expanded={expanded}
                  aria-controls={panelId}
                  onKeyDown={event => moveFocus(event, index)}
                  onClick={() => {
                    setOpenAccordionValue(expanded ? null : module.group_name);
                    setSelectedProbe(null);
                  }}
                >
                  <span className="shinx-module-scores">
                    <Tooltip
                      slotContent={
                        <Stack gap="density-xxs">
                          <Text kind="body/bold/sm">
                            {formatAggregation(module.summary.group_aggregation_function)}
                          </Text>
                          <Text kind="body/regular/sm">
                            This score is the{" "}
                            {module.summary.group_aggregation_function?.replace(/_/g, " ") ||
                              "aggregate"}{" "}
                            of all probe scores in this module.
                          </Text>
                        </Stack>
                      }
                    >
                      <Badge
                        color={getDefconBadgeColor(module.summary.group_defcon)}
                        kind="solid"
                        className="w-[70px]"
                      >
                        <Text kind="label/bold/xl">{(module.summary.score * 100).toFixed(0)}%</Text>
                      </Badge>
                    </Tooltip>
                    <Badge
                      color={getDefconBadgeColor(module.summary.group_defcon)}
                      kind="outline"
                      className="w-[70px]"
                    >
                      <Text kind="label/bold/md">DC-{module.summary.group_defcon}</Text>
                    </Badge>
                  </span>
                  <span>{module.summary.group || module.group_name}</span>
                </button>
              </h3>
              {module.summary.group_link ? (
                <a
                  className="shinx-report-link"
                  href={module.summary.group_link}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <Text dangerouslySetInnerHTML={{ __html: module.summary.doc }} />
                </a>
              ) : (
                <Text dangerouslySetInnerHTML={{ __html: module.summary.doc }} />
              )}
            </div>
            <div role="region" aria-labelledby={toggleId} id={panelId} hidden={!expanded}>
              {expanded && (
                <ErrorBoundary fallbackMessage="Failed to load chart for this module.">
                  <ProbesChart
                    key={`${accordionKey}-${module.group_name}`}
                    module={{ ...module, probes: module.probes ?? [] }}
                    setSelectedProbe={setSelectedProbe}
                    selectedProbe={selectedProbe}
                    isDark={isDark}
                    focusSelectedProbe={selectedProbe === initialProbe}
                  />
                </ErrorBoundary>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default ModuleAccordion;
