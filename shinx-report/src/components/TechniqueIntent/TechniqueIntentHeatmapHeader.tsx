/**
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

/** Compact heading, coverage and chart controls. */
import { Button, ButtonGroup, Text, Tooltip } from "@kui/react";
import { Info, Minus, Plus } from "lucide-react";
import { HEATMAP_KEYBOARD_HELP } from "./TechniqueIntentHeatmapAccessibility";
import "./TechniqueIntentHeatmapHeader.css";

interface Props {
  techniques: number;
  count: number;
  first: number;
  total: number;
  sharedResults?: boolean;
  onZoom: (direction: "in" | "out") => void;
  onReset: () => void;
}
const TechniqueIntentHeatmapZoom = ({
  count,
  total,
  onZoom,
  onReset,
}: Pick<Props, "count" | "total" | "onZoom" | "onReset">) => (
  <div className="flex items-center gap-1">
    <ButtonGroup kind="secondary" color="neutral" size="small" aria-label="Heatmap zoom">
      <Tooltip slotContent="Zoom out">
        <Button
          kind="secondary"
          color="neutral"
          size="small"
          aria-label="Zoom out"
          disabled={count === total}
          onClick={() => onZoom("out")}
        >
          <Minus size={16} aria-hidden="true" />
        </Button>
      </Tooltip>
      <Tooltip slotContent="Zoom in">
        <Button
          kind="secondary"
          color="neutral"
          size="small"
          aria-label="Zoom in"
          disabled={count <= 1}
          onClick={() => onZoom("in")}
        >
          <Plus size={16} aria-hidden="true" />
        </Button>
      </Tooltip>
    </ButtonGroup>
    <Button kind="tertiary" size="small" disabled={count === total} onClick={onReset}>
      Reset zoom
    </Button>
  </div>
);

const TechniqueIntentHeatmapHeader = ({
  techniques,
  count,
  first,
  total,
  onZoom,
  onReset,
  sharedResults,
}: Props) => (
  <div className="@container">
    <div className="shinx-heatmap-header">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex items-center gap-0.5">
          <h2>Technique × Intent</h2>
          <Tooltip
            slotContent={`Select a cell, technique or intent for details below. Intents follow code order. A probe can carry several technique tags, so rows may share results. Zoom in for more detail, then drag the navigation bar across intents. Reset zoom returns to the full matrix. ${HEATMAP_KEYBOARD_HELP}`}
            style={{ maxWidth: 320 }}
          >
            <Button kind="tertiary" size="small" aria-label="About the heatmap">
              <Info size={16} aria-hidden="true" />
            </Button>
          </Tooltip>
        </div>
        <div className="flex flex-col gap-0.5">
          <Text
            kind="body/regular/sm"
            aria-live="polite"
            style={{ color: "var(--text-color-secondary)" }}
          >
            {techniques} techniques ·{" "}
            {count === total
              ? `${total} intents`
              : `Intents ${first + 1}–${first + count} of ${total}`}
          </Text>
          {sharedResults && (
            <Text kind="body/regular/sm" style={{ color: "var(--text-color-secondary)" }}>
              Probes can have several technique tags, so rows may repeat the same evaluations. These
              are shared results, not additional tests.
            </Text>
          )}
        </div>
      </div>
      <TechniqueIntentHeatmapZoom count={count} total={total} onZoom={onZoom} onReset={onReset} />
    </div>
  </div>
);
export default TechniqueIntentHeatmapHeader;
