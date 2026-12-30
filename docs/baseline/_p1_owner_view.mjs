// 负责人体验验证：用**全新浏览器 profile**（无任何 localStorage）打开快捷方式指向的地址，
// 验证是否一步直达画布演示，而不是停在登录页/首页。
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const PUPPETEER_ENTRY =
  "C:\\AI\\Ai_Agent\\AI自媒体赛道\\toonflow\\node_modules\\.bun\\puppeteer-core@25.12.0\\node_modules\\puppeteer-core\\lib\\puppeteer\\puppeteer-core.js";
const { default: puppeteer } = await import(pathToFileURL(PUPPETEER_ENTRY).href);

const OUT = "C:\\AI\\Ai_Agent\\AI自媒体赛道\\docs\\baseline";
const BASE = "http://127.0.0.1:3000";
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profile = path.join(process.env.TEMP, "owner_" + Math.random().toString(36).slice(2, 10));
fs.mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: CHROME, headless: "new", userDataDir: profile,
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--disable-dev-shm-usage"],
  protocolTimeout: 240000, defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
try {
  // 全新 profile：localStorage 为空，模拟负责人第一次双击快捷方式
  await page.goto(BASE + "/#/workspace", { waitUntil: "networkidle2", timeout: 60000 });
  await sleep(20000);
  const info = await page.evaluate(() => ({
    url: location.href,
    hash: location.hash,
    text: (document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 600),
    nodes: document.querySelectorAll(".vue-flow__node").length,
    edges: document.querySelectorAll(".vue-flow__edge").length,
    handles: document.querySelectorAll(".vue-flow__handle").length,
    nodeIds: [...document.querySelectorAll(".vue-flow__node")].map((n) => n.getAttribute("data-id")),
    handleIds: [...document.querySelectorAll(".vue-flow__handle")].map((h) => h.getAttribute("data-handleid")),
    handleTitles: [...new Set([...document.querySelectorAll(".vue-flow__handle")].map((h) => h.getAttribute("title")).filter(Boolean))],
    canvasName: [...document.querySelectorAll("*")].filter((e) => (e.textContent || "").trim() === "p1TypedEdges").length,
    localStorageKeys: Object.keys(localStorage),
  }));
  await page.screenshot({ path: path.join(OUT, "_shot_10_owner_first_open.png") });
  console.log("=== 全新 profile 打开 http://127.0.0.1:3000/#/workspace ===");
  console.log(JSON.stringify(info, null, 2));
  const landed =
    info.hash.includes("/workspace") &&
    info.nodes === 4 &&
    info.edges === 2 &&
    info.handles === 8;
  console.log("\n=> 一步直达画布演示:", landed ? "PASS" : "FAIL");
} catch (e) {
  console.error("ERR " + String(e).slice(0, 600));
  process.exitCode = 1;
} finally {
  await browser.close().catch(() => {});
  fs.rmSync(profile, { recursive: true, force: true });
}
