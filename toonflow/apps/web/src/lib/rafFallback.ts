/**
 * requestAnimationFrame 节流兜底。
 *
 * == 为什么需要它 ==
 * Vue `<transition>` 的 `nextFrame` 是纯双层 `requestAnimationFrame`（没有任何超时兜底）。
 * 在窗口失焦、被遮挡或桌面 WebView 节流时，浏览器会暂停/拉长 rAF：
 * - 下拉弹出层（el-select 硬编码 `el-zoom-in-top` 过渡）永久卡在 `enter-from`（opacity:0、scaleY(0)）；
 * - 用户再点开关时 leave 的双层 rAF 同样走不完，`display:none` 不落盘，
 *   于是 `enter-from` 与 `leave-from leave-active` 同时残留在 class 与 Vue 的过渡类缓存里，
 *   弹层变成 display:block 但 opacity:0、高度为 0 —— 表现为「缩放后点下拉打不开」。
 *
 * == 兜底口径 ==
 * 给每次 rAF 配一个短超时（32ms）：正常前台（60Hz 约 16ms）原生 rAF 先到并取消定时器，行为完全不变；
 * rAF 被节流时由 setTimeout 用 `performance.now()` 时间戳接管推进。
 * `cancelAnimationFrame` 同时取消两边，语义与原生保持一致。全页只安装一次，幂等。
 */
export function installRafFallback() {
  const marker = "__rafFallbackInstalled";
  const target = window as unknown as Record<string, unknown>;
  if (target[marker]) return;
  target[marker] = true;

  const nativeRaf = window.requestAnimationFrame.bind(window);
  const nativeCancelRaf = window.cancelAnimationFrame.bind(window);
  const tasks = new Map<number, { nativeId: number; timer: ReturnType<typeof setTimeout> }>();
  let sequence = 1;

  const cancel = (id: number) => {
    const entry = tasks.get(id);
    if (!entry) return;
    tasks.delete(id);
    nativeCancelRaf(entry.nativeId);
    clearTimeout(entry.timer);
  };

  window.requestAnimationFrame = ((callback: FrameRequestCallback) => {
    const id = sequence++;
    let done = false;
    const run = (timestamp: number) => {
      if (done) return;
      done = true;
      cancel(id);
      callback(timestamp);
    };
    const nativeId = nativeRaf(timestamp => run(timestamp));
    const timer = setTimeout(() => run(performance.now()), 32);
    tasks.set(id, { nativeId, timer });
    return id;
  }) as typeof window.requestAnimationFrame;

  window.cancelAnimationFrame = ((id: number) => {
    cancel(id);
  }) as typeof window.cancelAnimationFrame;
}
