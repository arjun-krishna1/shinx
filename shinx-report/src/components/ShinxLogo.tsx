/**
 * @file ShinxLogo.tsx
 * @description SHINX logo component with theme-aware color inversion.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import React from "react";
import { useTheme } from "@kui/react";
import shinxLogo from "../assets/shinx.svg";

/** Props for ShinxLogo component */
interface ShinxLogoProps {
  height?: string;
  alt?: string;
}

/**
 * SHINX logo image with automatic light/dark theme adaptation.
 * Inverts colors in light mode to maintain visibility.
 *
 * @param props - Component props
 * @param props.height - Logo height (CSS value)
 * @param props.alt - Alt text for accessibility
 * @returns Themed logo image element
 */
export default function ShinxLogo({
  height = "26px",
  alt = "SHINX Logo",
}: ShinxLogoProps): React.ReactElement {
  const { theme } = useTheme();

  return (
    <img
      src={shinxLogo}
      alt={alt}
      style={{
        height,
        filter: theme === "light" ? "invert(1) hue-rotate(180deg)" : "none",
      }}
    />
  );
}
