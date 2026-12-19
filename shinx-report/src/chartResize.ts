// echarts-for-react owns one observer callback per chart element.
const bindings = new WeakMap<HTMLElement, () => void>();

export function clear(element: HTMLElement) {
  bindings.get(element)?.();
}

export function bind(element: HTMLElement, notify: (element: HTMLElement) => void) {
  clear(element);
  let width = element.clientWidth;
  let height = element.clientHeight;
  let frame: number | undefined;

  const observer = new ResizeObserver(() => {
    if (bindings.get(element) !== dispose || frame !== undefined) return;
    frame = requestAnimationFrame(() => {
      frame = undefined;
      if (bindings.get(element) !== dispose) return;
      if (width === element.clientWidth && height === element.clientHeight) return;
      width = element.clientWidth;
      height = element.clientHeight;
      notify(element);
    });
  });

  function dispose() {
    if (bindings.get(element) !== dispose) return;
    bindings.delete(element);
    observer.disconnect();
    if (frame !== undefined) cancelAnimationFrame(frame);
  }

  bindings.set(element, dispose);
  observer.observe(element);
  // The wrapper ignores its first callback to protect the initial animation.
  // Prime even a hidden chart so the first real size change reaches ECharts.
  notify(element);
  return dispose;
}
