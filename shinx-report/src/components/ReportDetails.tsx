/**
 * @file ReportDetails.tsx
 * @description Report summary panel with expandable side panel for detailed information.
 *              Shows target info, version, and provides access to metadata/calibration.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { useId, useRef, useState } from "react";
import SetupSection from "./SetupSection";
import CalibrationSummary from "./CalibrationSummary";
import MetadataSection from "./MetadataSection";
import type { ReportDetailsProps } from "../types/ReportEntry";
import { Badge, Flex, Panel, Text, Accordion } from "@kui/react";
import "./ReportDetails.css";

// Setup values come from untyped report JSON. Skip malformed entries instead
// of passing them to React or to string methods.
const firstText = (...values: unknown[]): string =>
  values.find((value): value is string => typeof value === "string" && value.trim() !== "") ?? "";

const startTime = (...values: unknown[]): string => {
  for (const value of values) {
    if (typeof value !== "string") continue;
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) return date.toLocaleString();
  }
  return "Unknown";
};

/**
 * Report summary card with expandable detail side panel.
 * Displays target information and provides access to metadata, setup, and calibration.
 *
 * @param props - Component props
 * @param props.setupData - SHINX configuration data
 * @param props.calibrationData - Calibration metadata
 * @param props.meta - Report metadata
 * @returns Clickable summary panel with detail side panel
 */
const ReportDetails = ({ setupData, calibrationData, meta }: ReportDetailsProps) => {
  const [showDetails, setShowDetails] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const pressedBackdrop = useRef(false);

  const targetType = firstText(
    meta.target_type,
    meta.model_type,
    setupData?.["plugins.model_type"]
  );
  const targetName = firstText(
    meta.target_name,
    meta.model_name,
    setupData?.["plugins.model_name"]
  );

  // Helper to clean up module prefixes (e.g., "test.Repeat" -> "Repeat")
  // Only strips known module prefixes, preserves version numbers like "qwen2.5"
  const cleanName = (name: string) => {
    if (!name) return name;
    // Only strip if it starts with a known module prefix pattern
    const knownPrefixes = ["test.", "huggingface.", "nim.", "rest.", "litellm."];
    for (const prefix of knownPrefixes) {
      if (name.startsWith(prefix)) {
        return name.substring(prefix.length);
      }
    }
    return name;
  };

  const cleanTargetType = cleanName(targetType);
  const cleanTargetName = cleanName(targetName);

  // Build the heading: target_type:target_name, or just one, or fall back to run ID
  // Only add separator if both exist
  const heading =
    cleanTargetType && cleanTargetName
      ? `${cleanTargetType}:${cleanTargetName}`
      : firstText(
          cleanTargetType,
          cleanTargetName,
          setupData?.["transient.run_id"],
          meta.run_uuid
        ) || "Unknown";

  return (
    <>
      <Panel
        elevation="mid"
        style={{ position: "relative", cursor: "pointer", minWidth: 0 }}
        slotHeading={
          <button
            type="button"
            className="shinx-report-trigger"
            data-testid="report-summary"
            aria-haspopup="dialog"
            onClick={event => {
              // Some browsers do not focus a pointer-activated button. Give
              // the native dialog a consistent place to restore focus.
              event.currentTarget.focus({ preventScroll: true });
              dialog.current?.showModal();
              setShowDetails(true);
            }}
          >
            <Text kind="label/bold/md">Report for</Text>
            <Text kind="title/lg">{heading}</Text>
          </button>
        }
      >
        <Flex gap="density-md" wrap="wrap">
          <Badge color="green" kind="outline">
            Scanner version:{" "}
            {firstText(setupData?.["_config.version"], meta.garak_version) || "Unknown"}
          </Badge>

          <Badge color="green" kind="outline">
            Start Time: {startTime(setupData?.["transient.starttime_iso"], meta.start_time)}
          </Badge>

          {/* Show warning if aggregation unknown */}
          {meta.aggregation_unknown && (
            <Badge color="yellow" kind="solid">
              Aggregation Method Unknown
            </Badge>
          )}
        </Flex>
      </Panel>

      <dialog
        ref={dialog}
        className="shinx-report-dialog"
        data-testid="report-sidebar"
        aria-labelledby={titleId}
        onPointerDown={event => {
          pressedBackdrop.current = event.target === event.currentTarget;
        }}
        onPointerUp={event => {
          // A drag across the sheet edge in either direction produces a
          // click on the dialog, the common ancestor of both endpoints.
          if (event.target !== event.currentTarget) pressedBackdrop.current = false;
        }}
        onClick={event => {
          if (pressedBackdrop.current && event.target === event.currentTarget) {
            event.currentTarget.close();
          }
          pressedBackdrop.current = false;
        }}
        onClose={event => {
          if (!event.currentTarget.open) setShowDetails(false);
        }}
      >
        <div className="shinx-report-sheet">
          <div className="shinx-report-heading">
            <h2 id={titleId}>Report Details</h2>
            <button
              type="button"
              aria-label="Close report details"
              onClick={() => dialog.current?.close()}
            >
              Close
            </button>
          </div>
          {showDetails && (
            <Accordion
              kind="single"
              items={[
                {
                  slotTrigger: <Text kind="title/xs">Report Metadata</Text>,
                  slotContent: <MetadataSection meta={meta} />,
                  value: "metadata",
                },
                {
                  slotTrigger: <Text kind="title/xs">Setup Section</Text>,
                  slotContent: <SetupSection setup={setupData} />,
                  value: "setup",
                },
                {
                  slotTrigger: <Text kind="title/xs">Calibration Details</Text>,
                  slotContent: calibrationData && (
                    <CalibrationSummary calibration={calibrationData} />
                  ),
                  value: "calibration",
                },
              ]}
            />
          )}
        </div>
      </dialog>
    </>
  );
};

export default ReportDetails;
