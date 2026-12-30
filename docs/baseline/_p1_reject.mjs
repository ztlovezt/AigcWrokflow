// P1 画布 typed edges 类型拒绝验证（真实浏览器拖拽）
// 1) STRING→IMAGE 不兼容：text2.text(源) → img1.in(目标)  应被拒绝，不生成边
// 2) IMAGE→IMAGE 兼容对照：text1 无 image 输出，改用 imgGen1.image → img2（不存在）——见脚本内说明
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
const profile = path.join(process.env.TEMP, "p1rej_" + Math.random().toString(36).slice(2, 10));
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

const state = () => page.evaluate(() => ({
  nodes: document.querySelectorAll(".vue-flow__node").length,
  edges: document.querySelectorAll(".vue-flow__edge").length,
  valid: document.querySelectorAll(".vue-flow__handle-valid").length,
  invalid: document.querySelectorAll(".vue-flow__handle-invalid").length,
  connecting: document.querySelectorAll(".vue-flow__connection").length,
  edgeIds: [...document.querySelectorAll(".vue-flow__edge")].map((e) => e.getAttribute("data-id") || e.id),
  handleAttrs: [...document.querySelectorAll(".vue-flow__node")].map((n) => ({
    id: n.getAttribute("data-id"),
    handles: [...n.querySelectorAll(".vue-flow__handle")].map((h) => ({
      cls: h.className.replace("vue-flow__handle ", "").split(" ").slice(0, 3).join("."),
      attrs: Object.fromEntries([...h.attributes].map((a) => [a.name, a.value])),
    })),
  })),
  toast: [...document.querySelectorAll(".el-message, .el-notification, .el-toast")].map((e) => (e.innerText || "").replace(/\s+/g, " ").trim()).filter(Boolean),
}));

async function drag(srcSel, dstSel, tag) {
  const before = await state();
  const src = await page.$(srcSel);
  const dst = await page.$(dstSel);
  if (!src || !dst) return { tag, error: "handle not found", src: !!src, dst: !!dst, before };
  const sb = await src.boundingBox();
  const db = await dst.boundingBox();
  await page.mouse.move(sb.x + sb.width / 2, sb.y + sb.height / 2);
  await page.mouse.down();
  await page.mouse.move(sb.x + sb.width / 2, sb.y + 60, { steps: 12 });
  await page.mouse.move(db.x + db.width / 2, db.y + db.height / 2, { steps: 30 });
  await sleep(1500);
  const mid = await state();
  await page.screenshot({ path: path.join(OUT, `_shot_${tag}_dragging.png`) });
  await page.mouse.up();
  await sleep(3500);
  const after = await state();
  await page.screenshot({ path: path.join(OUT, `_shot_${tag}_result.png`) });
  const res = {
    tag, before: { edges: before.edges, valid: before.valid },
    mid: { valid: mid.valid, invalid: mid.invalid, connecting: mid.connecting },
    after: { edges: after.edges, valid: after.valid, edgeIds: after.edgeIds, toast: after.toast },
    delta: after.edges - before.edges,
  };
  console.log(`\n=== ${tag} ===`);
  console.log(JSON.stringify(res, null, 2));
  return res;
}

try {
  await page.goto(BASE + "/#/workspace", { waitUntil: "networkidle2", timeout: 60000 });
  await sleep(20000);
  const st = await state();
  console.log("=== 画布初始状态 ===");
  console.log(JSON.stringify({ nodes: st.nodes, edges: st.edges, handles: st.handleAttrs }, null, 2));

  // ① 类型不兼容：text2 的 source(text:STRING) → img1 的 target(in:IMAGE)
  const r1 = await drag(
    '.vue-flow__node[data-id="text2"] .vue-flow__handle-right',
    '.vue-flow__node[data-id="img1"] .vue-flow__handle-left',
    "08_reject_string_to_image"
  );

  // ② 兼容对照：text1 的 source(text:STRING) → imgGen1 的 target(in:IMAGE|STRING)
  const r2 = await drag(
    '.vue-flow__node[data-id="text1"] .vue-flow__handle-right',
    '.vue-flow__node[data-id="imgGen1"] .vue-flow__handle-left',
    "09_allow_string_to_multi"
  );

  console.log("\n=== errors ===");
  console.log(JSON.stringify([...new Set(errors)].slice(0, 8), null, 2));
  fs.writeFileSync(path.join(OUT, "_p1_reject_result.json"), JSON.stringify({ r1, r2, errors: [...new Set(errors)] }, null, 2), "utf8");
} catch (e) {
  console.error("ERR " + String(e).slice(0, 700));
  process.exitCode = 1;
} finally {
  await browser.close().catch(() => {});
  fs.rmSync(profile, { recursive: true, force: true });
}
