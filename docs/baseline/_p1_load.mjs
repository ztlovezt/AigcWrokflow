import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const PUPPETEER_ENTRY =
  "C:\\AI\\Ai_Agent\\AI自媒体赛道\\toonflow\\node_modules\\.bun\\puppeteer-core@25.12.0\\node_modules\\puppeteer-core\\lib\\puppeteer\\puppeteer-core.js";
const { default: puppeteer } = await import(pathToFileURL(PUPPETEER_ENTRY).href);
const BASE = "http://127.0.0.1:3000";
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profile = path.join(process.env.TEMP, "p1load_" + Math.random().toString(36).slice(2, 10));
fs.mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: CHROME, headless: "new", userDataDir: profile,
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--disable-dev-shm-usage"],
  protocolTimeout: 180000, defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
const logs = [];
page.on("console", (m) => logs.push(`[${m.type()}] ${m.text().slice(0, 300)}`));
page.on("pageerror", (e) => logs.push("[pageerror] " + String(e).slice(0, 300)));
const failedReq = [];
page.on("requestfailed", (r) => failedReq.push(r.url() + " :: " + (r.failure()?.errorText || "")));
const resp = [];
page.on("response", (r) => { if (r.url().includes("/api/nodes/")) resp.push(r.status() + " " + r.url()); });
try {
  await page.goto(BASE + "/#/workspace", { waitUntil: "networkidle2", timeout: 60000 });
  await sleep(25000);
  const info = await page.evaluate(() => ({
    nodeClasses: [...new Set([...document.querySelectorAll(".vue-flow__node")].map((n) => n.className))],
    nodeCount: document.querySelectorAll(".vue-flow__node").length,
    globalNodes: Object.keys(window.toonflowNodes || {}),
    nodeHost: !!(window.toonflowNodeHost),
    hostKeys: window.toonflowNodeHost ? Object.keys(window.toonflowNodeHost) : [],
    scripts: [...document.querySelectorAll("script[src]")].map((s) => s.getAttribute("src")).filter((s) => s && s.includes("node")).slice(0, 12),
  }));
  console.log("=== 运行时状态 ===");
  console.log(JSON.stringify(info, null, 2));
  console.log("\n=== /api/nodes/ 响应 ===");
  console.log([...new Set(resp)].join("\n") || "(none)");
  console.log("\n=== 失败请求 ===");
  console.log([...new Set(failedReq)].slice(0, 10).join("\n") || "(none)");
  console.log("\n=== 控制台（前 40 条）===");
  console.log(logs.slice(0, 40).join("\n") || "(none)");
  fs.writeFileSync(path.join(process.env.TEMP, "p1load_logs.txt"), logs.join("\n"), "utf8");
} catch (e) { console.error("ERR " + String(e).slice(0, 500)); }
finally { await browser.close().catch(() => {}); fs.rmSync(profile, { recursive: true, force: true }); }
