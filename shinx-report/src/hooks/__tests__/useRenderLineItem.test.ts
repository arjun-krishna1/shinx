import { describe, it, expect } from "vitest";
import type { EChartsRenderItemAPI } from "../../types/echarts.d";
import type { ChartLineData } from "../../types/ProbesChart";
import { useRenderLineItem } from "../useRenderLineItem";

describe("useRenderLineItem", () => {
  it("produces correct shape and style from api values", () => {
    const render = useRenderLineItem();

    const values: ChartLineData["value"] = [1.5, 1, "#00ff00"];
    const api: EChartsRenderItemAPI = {
      coord: ([x, y]) => [x * 10, y * 20],
      value: (i) => values[i],
      size: (size) => size,
      style: (style = {}) => style,
      styleEmphasis: (style = {}) => style,
      visual: () => undefined,
      barLayout: () => [],
      currentSeriesIndices: () => [0],
      font: () => "12px sans-serif",
    };

    const result = render(null, api);
    expect(result).toEqual({
      type: "line",
      shape: { x1: 0, y1: 20, x2: 15, y2: 20 },
      style: { stroke: "#00ff00", lineWidth: 2 },
    });
  });
});
