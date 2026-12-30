/**
 * T2「一句话搭白模」AI 端到端（U3 定案实现 · 2026-12-10）。
 *
 * 链路：一句场景描述 → MiniMax-M3.1-Flash 生成 Kiln 程序源码（AI authoring）
 * → 本地 `kiln validate`（语法/沙箱检查）→ 本地 `kiln render`（离线、真实渲染，
 * 无密钥）→ GLB + 六视图落工作区。
 *
 * 边界：
 * - **Toonflow 自带 agent 路径保持不变**（Kiln 自带 generation adapter 不动）；
 *   本路由是新增的直连 authoring 通道；
 * - API key 只从环境变量 `MINIMAX_API_KEY` 读（用户注入），缺 ⇒ 400 fail-closed；
 * - render/validate 都可能失败：逐段返回 reason_code，不伪造 GLB；
 * - 生成的程序源码、validate 回执、render 耗时都随响应返回，供验收留痕。
 */
import { Router } from "express";
import { join, resolve } from "node:path";
import { mkdir, writeFile } from "node:fs/promises";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { error, success } from "@/lib/responseFormat";
import { callMinimaxChat, minimaxFailureResponse, stripCodeFence } from "@/utils/media/minimax";

export default Router().post(
  "/",
  validateFields({
    description: z.string().min(1).max(2000),
    outDir: z.string().min(1).optional(),
  }),
  async (req, res) => {
    const description = req.body.description as string;
    const stamp = new Date().toISOString().replace(/[-:T]/g, "").slice(0, 14);
    // ① data 目录与 Kiln 引擎定位：以 data 目录为基准（conf 模块启动时已设
    //    TOONFLOW_DATA_DIR）——构建产物（build/server/index.js）里
    //    import.meta.dirname 不是源码目录，不能向上数层级。
    const dataDirectory = process.env.TOONFLOW_DATA_DIR
      ?? resolve(import.meta.dirname, "../../../../../../data");
    const sceneDir = resolve(
      (req.body.outDir as string | undefined)
        ?? join(dataDirectory, "kiln-scenes", stamp),
    );
    try {
      // Kiln 引擎：复用 trumanMap 插件已下载的本地引擎（离线渲染、无密钥）
      const kilnExe = resolve(
        dataDirectory,
        "tools/pluginResources/trumanMap/node_modules/.bin/kiln.exe",
      );
      const kiln = Bun.file(kilnExe);
      if (!(await kiln.exists())) {
        return res.status(400).json(error("Kiln 引擎不存在，请先在白模预演页完成引擎准备", { reason_code: "kiln_not_found" }, 400));
      }
      await mkdir(sceneDir, { recursive: true });

      // ② MiniMax authoring：一句描述 → Kiln 程序源码
      //    强约束：给完整可运行模板 + API 白名单，模型只按描述改几何，
      //    避免自由发挥写成 async 探索式代码（沙箱禁 process/require/async 包装）。
      const programText = stripCodeFence(await callMinimaxChat({
        messages: [
          {
            role: "system",
            content: [
              "你是 Kiln 白模场景程序作者。输出一个**普通同步 JavaScript** 程序文件（不要 async/await 包装、不要 IIFE、不要 markdown 栅栏、不要解释）。\n",
              "硬性规则：\n",
              "1. 必须有 `const meta = { name: '场景名' };` 和 `function build() { ... return root; }`；build() 里第一句 `const root = createRoot('SceneName');`。\n",
              "2. 只允许这些全局函数：createRoot(name)、createPivot(name,[x,y,z],parent)、createPart(name,geometry,material,{position:[x,y,z],parent})、boxGeo(depth,height,width)、cylinderGeo(radiusTop,radiusBottom,height)、cylinderXGeo/cylinderYGeo/cylinderZGeo、sphereGeo(radius,w,h)、planeGeo(width,depth)、gameMaterial(0xRRGGBB)。\n",
              "3. 坐标单位=米，+Y 向上，地面 y=0；物体用简单体块（白模），position 为 [x,y,z] 中心点。\n",
              "4. **禁止**：process、require、import、网络/文件访问、kiln_discover、async 函数、注释以外的任何解释文字。\n",
              "参考模板（语法必须严格同构，只按用户描述增删改物体）：\n",
              "const meta = { name: 'Studio table' };\n",
              "function build() {\n",
              "  const root = createRoot('StudioTable');\n",
              "  const wood = gameMaterial(0x8a6a4a);\n",
              "  const metal = gameMaterial(0x555a60);\n",
              "  const floor = gameMaterial(0x303236);\n",
              "  createPart('Floor', planeGeo(8, 8), floor, { position: [0, 0, 0], parent: root });\n",
              "  createPart('TableTop', boxGeo(0.9, 0.06, 1.6), wood, { position: [0, 0.74, 0], parent: root });\n",
              "  createPart('TableLegA', boxGeo(0.06, 0.72, 0.06), metal, { position: [-0.4, 0.36, -0.7], parent: root });\n",
              "  createPart('TableLegB', boxGeo(0.06, 0.72, 0.06), metal, { position: [0.4, 0.36, 0.7], parent: root });\n",
              "  createPart('ChairSeat', boxGeo(0.45, 0.05, 0.45), wood, { position: [1.2, 0.45, 0], parent: root });\n",
              "  createPart('ChairBack', boxGeo(0.45, 0.5, 0.05), wood, { position: [1.2, 0.75, -0.2], parent: root });\n",
              "  return root;\n",
              "}\n",
              "现在按用户描述生成同类程序（物体数量/位置/颜色随描述变化；白模即可，不要灯光/相机/动画）。",
            ].join(""),
          },
          { role: "user", content: description },
        ],
      }));
      const programPath = join(sceneDir, "scene.program.js");
      await writeFile(programPath, programText, "utf8");

      // ③ kiln validate：语法与沙箱检查（不渲染）
      const validateProc = Bun.spawn([kilnExe, "validate", programPath, "--json"], {
        cwd: sceneDir, stdout: "pipe", stderr: "pipe", stdin: "ignore",
      });
      const validateOut = await new Response(validateProc.stdout).text();
      await validateProc.exited;
      if (validateProc.exitCode !== 0) {
        return res.status(502).json(error(
          `Kiln 程序校验未通过（AI 生成的源码需修正后再试）`,
          { reason_code: "validate_failed", detail: validateOut.slice(0, 2000) }, 502));
      }

      // ④ kiln render：离线真实渲染（GLB + 六视图 contact sheet）
      const renderProc = Bun.spawn(
        [kilnExe, "render", programPath,
         "--out", join(sceneDir, "scene.glb"),
         "--views", join(sceneDir, "views.png"), "--json"],
        { cwd: sceneDir, stdout: "pipe", stderr: "pipe", stdin: "ignore" },
      );
      const renderOut = await new Response(renderProc.stdout).text();
      await renderProc.exited;
      if (renderProc.exitCode !== 0) {
        return res.status(502).json(error(
          "Kiln 渲染未通过（程序校验过但渲染失败）",
          { reason_code: "render_failed", detail: renderOut.slice(0, 2000) }, 502));
      }
      const glbPath = join(sceneDir, "scene.glb");
      const glb = Bun.file(glbPath);
      if (!(await glb.exists())) {
        return res.status(502).json(error("渲染回执成功但 GLB 未落盘", { reason_code: "glb_missing" }, 502));
      }

      return res.json(success({
        scene_dir: sceneDir,
        program_path: programPath,
        glb_path: glbPath,
        glb_bytes: glb.size,
        views_path: join(sceneDir, "views.png"),
        validate_receipt: validateOut.slice(0, 2000),
        render_receipt: renderOut.slice(0, 2000),
        model: process.env.MINIMAX_MODEL ?? "MiniMax-M3.1-Flash",
      }));
    } catch (err) {
      return res.status(err instanceof Error && err.message.includes("MINIMAX_API_KEY") ? 400 : 502)
        .json(minimaxFailureResponse(err));
    }
  },
);
