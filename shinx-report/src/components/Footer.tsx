/**
 * @file Footer.tsx
 * @description Application footer with SHINX attribution link.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { Anchor, Flex, Text } from "@kui/react";

/**
 * Simple footer component with SHINX project attribution.
 *
 * @returns Centered footer with link to SHINX GitHub repository
 */
const Footer = () => {
  return (
    <Flex padding="density-2xl" justify="center" align="center">
      <Text data-testid="footer-shinx">
        Generated with{" "}
        <Anchor href="https://github.com/arjun-krishna1/shinx" target="_blank">
          SHINX
        </Anchor>
      </Text>
    </Flex>
  );
};

export default Footer;
