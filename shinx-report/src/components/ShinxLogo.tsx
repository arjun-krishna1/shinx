/**
 * @file ShinxLogo.tsx
 * @description SHINX logo component with theme-aware color inversion.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import React from "react";
import shinxLogo from "../assets/shinx.svg";

/** Props for ShinxLogo component */
interface ShinxLogoProps {
  height?: string;
  alt?: string;
  isDark?: boolean;
}

/**
 * SHINX logo image with automatic light/dark theme adaptation.
 * Inverts colors in light mode to maintain visibility.
 *
 * @param props - Component props
 * @param props.height - Logo height (CSS value)
 * @param props.alt - Alt text for accessibility
 * @param props.isDark - Effective report theme
 * @returns Themed logo image element
 */
export default function ShinxLogo({
  height = "26px",
  alt = "SHINX Logo",
  isDark = false,
}: ShinxLogoProps): React.ReactElement {
  return (
    <img
      src={shinxLogo}
      alt={alt}
      style={{
        height,
        filter: isDark ? "none" : "invert(1) hue-rotate(180deg)",
      }}
    />
  );
}
