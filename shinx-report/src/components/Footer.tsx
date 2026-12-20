/**
 * @file Footer.tsx
 * @description Application footer with SHINX attribution link.
 * @module components
 *
 * @copyright NVIDIA Corporation 2023-2026
 * @license Apache-2.0
 */

import { Flex, Text } from "@kui/react";

/**
 * Simple footer component with SHINX project attribution.
 *
 * @returns Centered footer with link to SHINX GitHub repository
 */
const Footer = () => {
  const template = document.getElementById("shinx-notices");
  const notices = template instanceof HTMLTemplateElement && template.content.textContent;
  return (
    <Flex padding="density-2xl" justify="center" align="center" direction="col" gap="density-md">
      <Text data-testid="footer-shinx">
        Generated with{" "}
        <a
          className="shinx-report-link"
          href="https://github.com/arjun-krishna1/shinx"
          target="_blank"
          rel="noopener"
        >
          SHINX
        </a>
      </Text>
      {notices && (
        <details style={{ maxWidth: "min(100%, 60rem)" }}>
          <summary style={{ cursor: "pointer" }}>Software licences and notices</summary>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{notices}</pre>
        </details>
      )}
    </Flex>
  );
};

export default Footer;
