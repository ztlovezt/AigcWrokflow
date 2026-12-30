import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const PUPPETEER_ENTRY =
  "C:\\AI\\Ai_Agent\\AI自媒体赛道\\toonflow\\node_modules\\.bun\\puppeteer-core@25.12.0\\node_modules\\puppeteer-core\\lib\\puppeteer\\puppeteer-core.js";
const { default: puppeteer } = await import(pathToFileURL(PUPPETEER_ENTRY).href);
const BASE = "http://127.0.0.1:3000";
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profile = path.join(process.env.TEMP, "p1insp_" + Math.random().toString(36).slice(2, 10));
fs.mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: CHROME, headless: "new", userDataDir: profile,
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--disable-dev-shm-usage"],
  protocolTimeout: 180000, defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
try {
  await page.goto(BASE + "/#/workspace", { waitUntil: "networkidle2", timeout: 60000 });
  await sleep(20000);
  const out = await page.evaluate(() => {
    const n = document.querySelector('.vue-flow__node[data-id="text1"]');
    const res = {
      nodeClass: n?.className || "",
      nodeOuter: (n?.outerHTML || "").slice(0, 1600),
      handleCount: n?.querySelectorAll(".vue-flow__handle").length,
      handleHtml: [...(n?.querySelectorAll(".vue-flow__handle") || [])].map((h) => h.outerHTML.slice(0, 400)),
      edges: [...document.querySelectorAll(".vue-flow__edge")].map((e) => ({
        id: e.getAttribute("data-id"),
        cls: e.className,
      })),
    };
    // 探测 VueFlow 实例：沿 __vueParentComponent 上溯，尝试拿到 store
    try {
      let el = n;
      let depth = 0;
      const chain = [];
      while (el && depth < 40) {
        const inst = el.__vueParentComponent || el.__vue__;
        if (inst) {
          chain.push({ depth, type: inst.type?.name || inst.type?.__name || String(inst.type).slice(0, 40) });
          const setupState = inst.setupState;
          if (setupState && typeof setupState === "object") {
            const keys = Object.keys(setupState);
            if (keys.includes("nodes") || keys.includes("nodeLookup")) {
              res.flowFound = { depth, keys: keys.slice(0, 40) };
              const nd = setupState.nodes;
              const arr = Array.isArray(nd) ? nd : nd?.value;
              if (Array.isArray(arr)) {
                res.flowNodes = arr.map((x) => ({
                  id: x.id, type: x.type,
                  handles: x.data?.handles,
                  sourceHandle: x.sourceHandle, targetHandle: x.targetHandle,
                }));
              }
              break;
            }
          }
          el = inst.proxy?.$el || el.parentElement;
        } else el = el.parentElement;
        depth++;
      }
      res.chain = chain.slice(0, 20);
    } catch (e) { res.probeError = String(e).slice(0, 200); }
    return res;
  });
  console.log(JSON.stringify(out, null, 2));
} catch (e) { console.error("ERR " + String(e).slice(0, 500)); }
finally { await browser.close().catch(() => {}); fs.rmSync(profile, { recursive: true, force: true }); }
