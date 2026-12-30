// P1 前端与画布能力基线演示（全程走真实 UI，不改上游代码、不绕过验证码）
// 路径：/hello → 稍后配置 → /home → 打开已有项目 → 目录浏览器选 myProject → /workspace → 打开 p1TypedEdges
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const PUPPETEER_ENTRY =
  "C:\\AI\\Ai_Agent\\AI自媒体赛道\\toonflow\\node_modules\\.bun\\puppeteer-core@25.12.0\\node_modules\\puppeteer-core\\lib\\puppeteer\\puppeteer-core.js";
const { default: puppeteer } = await import(pathToFileURL(PUPPETEER_ENTRY).href);

const ROOT = "C:\\AI\\Ai_Agent\\AI自媒体赛道";
const OUT = path.join(ROOT, "docs", "baseline");
const BASE = "http://127.0.0.1:3000";
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profile = path.join(process.env.TEMP, "p1demo_" + Math.random().toString(36).slice(2, 10));
fs.mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: CHROME, headless: "new", userDataDir: profile,
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--disable-dev-shm-usage"],
  protocolTimeout: 240000, defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
page.on("console", (m) => { if (m.type() === "error" && !m.text().includes("favicon")) errors.push(m.text().slice(0, 180)); });

const report = {};
async function snap(name, note) {
  const file = path.join(OUT, `_shot_${name}.png`);
  await page.screenshot({ path: file });
  const info = await page.evaluate(() => ({
    url: location.href,
    text: (document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 420),
    vueFlow: document.querySelectorAll(".vue-flow").length,
    nodes: document.querySelectorAll(".vue-flow__node").length,
    edges: document.querySelectorAll(".vue-flow__edge").length,
    handles: document.querySelectorAll(".vue-flow__handle").length,
    handleValid: document.querySelectorAll(".vue-flow__handle-valid").length,
    nodeIds: [...document.querySelectorAll(".vue-flow__node")].map((n) => n.getAttribute("data-id")),
    handles: [...document.querySelectorAll(".vue-flow__handle")].map((h) => ({
      id: h.getAttribute("data-handleid"),
      dir: h.classList.contains("vue-flow__handle-left") ? "target" : "source",
      cls: h.className.replace("vue-flow__handle ", ""),
    })),
  }));
  console.log(`\n=== ${name} === ${note}`);
  console.log(JSON.stringify(info, null, 2));
  report[name] = { note, file, ...info };
  return info;
}

try {
  // ── 1. 登录页 → 稍后配置 ───────────────────────────────
  await page.goto(BASE + "/", { waitUntil: "networkidle2", timeout: 60000 });
  await sleep(6000);
  await snap("01_hello", "登录页（图形验证码登录门真实存在）");

  await page.evaluate(() => {
    const hit = [...document.querySelectorAll("button,a,span,div")].filter((e) => (e.textContent || "").trim() === "稍后配置");
    hit[hit.length - 1]?.click();
  });
  await sleep(9000);
  await snap("02_home", "首页：项目 / 探索 / 素材库 / 插件市场 / 白模预演");

  // ── 2. 「打开已有项目」→ 目录浏览器 → myProject ────────
  const openedPicker = await page.evaluate(() => {
    const btn = document.querySelector("button.projectLaunch")
      || [...document.querySelectorAll("button")].find((b) => (b.getAttribute("title") || "").includes("打开已有项目"))
      || [...document.querySelectorAll("*")].find((e) => (e.textContent || "").includes("打开已有项目") && e.children.length === 0);
    if (!btn) return { ok: false };
    (btn.closest("button") || btn).click();
    return { ok: true, tag: btn.tagName, cls: (btn.className || "").toString().slice(0, 60) };
  });
  console.log("clicked 打开已有项目:", JSON.stringify(openedPicker));
  await sleep(6000);

  const hasDialog = await page.evaluate(() => !!document.querySelector(".el-dialog"));
  console.log("dialog visible:", hasDialog);

  // 在目录浏览器中进入 myProject
  const descended = await page.evaluate(() => {
    const btn = [...document.querySelectorAll(".el-dialog button.entryName, .el-dialog .el-table button")].find((b) => (b.textContent || "").trim() === "myProject");
    if (!btn) return false;
    btn.click();
    return true;
  });
  console.log("descended into myProject:", descended);
  await sleep(5000);
  await snap("03_picker", "目录浏览器：已进入 myProject（可见 p1TypedEdges.json）");

  // 选择此目录
  const confirmed = await page.evaluate(() => {
    const btn = [...document.querySelectorAll(".el-dialog__footer button, .el-dialog button")].find((b) => (b.textContent || "").trim() === "选择此目录");
    if (!btn) return false;
    btn.click();
    return true;
  });
  console.log("confirmed directory:", confirmed);
  await sleep(12000);
  await snap("04_workspace", "工作区：左侧画布列表 + 中部 VueFlow 画布");

  // ── 3. 打开 P1 演示画布 ────────────────────────────────
  const opened = await page.evaluate(() => {
    const hit = [...document.querySelectorAll("*")].filter((e) => (e.textContent || "").trim() === "p1TypedEdges" || (e.textContent || "").trim() === "p1TypedEdges.json");
    if (!hit.length) return { ok: false, n: 0 };
    const el = hit[hit.length - 1];
    (el.closest("li,div,button,a,span") || el).dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    el.click();
    return { ok: true, n: hit.length };
  });
  console.log("opened canvas:", JSON.stringify(opened));
  await sleep(16000);
  const canvasInfo = await snap("05_canvas_typed_edges", "P1 演示画布：typed handles + 类型兼容连线");
  report.canvasInfo = canvasInfo;

  // ── 4. 类型不兼容连线尝试：text2.text(STRING) → img1.in(IMAGE) ──
  let reject = null;
  const src = await page.$('.vue-flow__node[data-id="text2"] .vue-flow__handle-right');
  const dst = await page.$('.vue-flow__node[data-id="img1"] .vue-flow__handle-left');
  if (src && dst) {
    const sb = await src.boundingBox();
    const db = await dst.boundingBox();
    console.log("\nhandles:", JSON.stringify({ sb, db }));
    await page.mouse.move(sb.x + sb.width / 2, sb.y + sb.height / 2);
    await page.mouse.down();
    await page.mouse.move(sb.x + 90, sb.y - 40, { steps: 10 });
    await page.mouse.move(db.x + db.width / 2, db.y + db.height / 2, { steps: 30 });
    await sleep(1500);
    const mid = await page.evaluate(() => ({
      valid: document.querySelectorAll(".vue-flow__handle-valid").length,
      invalid: document.querySelectorAll(".vue-flow__handle-invalid").length,
      edges: document.querySelectorAll(".vue-flow__edge").length,
    }));
    console.log("mid-drag:", JSON.stringify(mid));
    await snap("06_typed_edge_drag", "拖拽中：STRING→IMAGE 不兼容，目标端口不亮 valid");
    await page.mouse.up();
    await sleep(4000);
    reject = await page.evaluate(() => ({
      edges: document.querySelectorAll(".vue-flow__edge").length,
      valid: document.querySelectorAll(".vue-flow__handle-valid").length,
      toast: (document.body?.innerText || "").match(/连接无效[^\n]{0,140}/)?.[0] || "",
    }));
    console.log("after drop:", JSON.stringify(reject));
    await snap("07_typed_edge_reject", "释放后：未生成边（类型不兼容被拒绝）");
  } else {
    console.log("handles not found:", { src: !!src, dst: !!dst });
  }
  report.reject = reject;
  report.errors = [...new Set(errors)];
  console.log("\n=== errors ===\n" + JSON.stringify([...new Set(errors)].slice(0, 10), null, 2));
  fs.writeFileSync(path.join(OUT, "_p1_demo_result.json"), JSON.stringify(report, null, 2), "utf8");
} catch (e) {
  console.error("ERR " + String(e).slice(0, 800));
  process.exitCode = 1;
} finally {
  await browser.close().catch(() => {});
  fs.rmSync(profile, { recursive: true, force: true });
}
