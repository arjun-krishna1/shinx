import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useDetectorChartOptions } from "../useDetectorChartOptions";
import { useProbeChartOptions } from "../useProbeChartOptions";
import { useTaxonomyCellChartOptions } from "../useTaxonomyCellChartOptions";

afterEach(() => vi.unstubAllGlobals());

describe("chart motion preferences", () => {
  it("updates all detail charts and their tooltips without reopening them", () => {
    const media = Object.assign(new EventTarget(), { matches: true });
    vi.stubGlobal("matchMedia", (query: string) => {
      expect(query).toBe("(prefers-reduced-motion: reduce)");
      return media;
    });

    const { result } = renderHook(() => [
      useProbeChartOptions([], null),
      useDetectorChartOptions([]).option,
      useTaxonomyCellChartOptions([], null).option,
    ]);
    for (const matches of [true, false, true]) {
      act(() => {
        media.matches = matches;
        media.dispatchEvent(new Event("change"));
      });
      for (const option of result.current) {
        expect(option).toMatchObject({
          animation: !matches,
          tooltip: { transitionDuration: matches ? 0 : 0.4 },
        });
      }
    }
  });
});
