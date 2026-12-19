import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { init, use as registerRenderer } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { bind, clear } from "../chartResize";

registerRenderer([SVGRenderer]);

class Observer {
  static instances: Observer[] = [];
  observe = vi.fn();
  disconnect = vi.fn();

  fire: () => void;
  constructor(fire: () => void) {
    this.fire = fire;
    Observer.instances.push(this);
  }
}

function container(width = 0) {
  const element = document.createElement("div");
  element.style.width = width + "px";
  element.style.height = "120px";
  Object.defineProperties(element, {
    clientWidth: { get: () => parseInt(element.style.width) },
    clientHeight: { get: () => parseInt(element.style.height) },
  });
  return element;
}

describe("standalone chart observer", () => {
  beforeEach(() => {
    vi.stubGlobal("ResizeObserver", Observer);
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame"] });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    Observer.instances = [];
  });

  it("primes a hidden chart and coalesces changes at the next frame", () => {
    const element = container();
    const notify = vi.fn();
    const dispose = bind(element, notify);
    const [observer] = Observer.instances;
    expect(observer.observe).toHaveBeenCalledWith(element);
    expect(notify).toHaveBeenCalledWith(element);
    observer.fire();
    vi.advanceTimersToNextFrame();
    expect(notify).toHaveBeenCalledTimes(1);
    element.style.width = "640px";
    observer.fire();
    element.style.height = "400px";
    observer.fire();
    expect(notify).toHaveBeenCalledTimes(1);
    vi.advanceTimersToNextFrame();
    expect(notify).toHaveBeenCalledTimes(2);
    dispose();
  });

  it("disconnects old callbacks and keeps a remount and sibling independent", () => {
    const element = container();
    const sibling = container();
    const old = vi.fn();
    const current = vi.fn();
    const other = vi.fn();
    const unbind = bind(element, old);
    const [first] = Observer.instances;
    element.style.width = "20px";
    first.fire();
    bind(element, current);
    bind(sibling, other);
    unbind();
    expect(first.disconnect).toHaveBeenCalledTimes(1);
    element.style.width = sibling.style.width = "30px";
    Observer.instances.forEach(observer => observer.fire());
    clear(sibling);
    clear(sibling);
    vi.advanceTimersToNextFrame();
    expect(old).toHaveBeenCalledTimes(1);
    expect(other).toHaveBeenCalledTimes(1);
    expect(current).toHaveBeenCalledTimes(2);
    clear(element);
    expect(Observer.instances[1].disconnect).toHaveBeenCalledTimes(1);
  });

  it("updates a real ECharts SVG and cancels pending work before disposal", () => {
    const element = container(400);
    const chart = init(element, undefined, { renderer: "svg" });
    // Mirror the wrapper's first-notification guard.
    let initial = true;
    bind(element, () => {
      if (!initial) chart.resize({ width: "auto", height: "auto" });
      initial = false;
    });
    const [observer] = Observer.instances;
    element.style.width = "270px";
    observer.fire();
    vi.advanceTimersToNextFrame();
    expect(chart.getWidth()).toBe(270);
    expect(element.querySelector("svg")?.getAttribute("width")).toBe("270");
    element.style.height = "180px";
    observer.fire();
    clear(element);
    expect(vi.getTimerCount()).toBe(0);
    chart.dispose();
    expect(chart.isDisposed()).toBe(true);
  });
});
