/**
 * POST /api/workspaces/assetCandidates —— **候选（未归属原图）与画布待选区**（只读）。
 *
 * == 与洋子的对应（fnd_3/fnd_4/fnd_5）==
 * * 洋子：候选是 `state.candidates[]`（一张已存在但没归入槽位的图），
 *   `candidate.onCandidateBoard` 标记它是否在画布待选区。
 * * 我方：候选板标记写在**画布节点**的 `data.onCandidateBoard` 上 ——
 *   画布就是我方唯一的事实源（洋子的画布与候选也同源）。
 *
 * == 为什么这个接口**只读** ==
 * 画布保存是「整份覆盖 + 500ms 防抖」，服务端直改 `画布*.json` 会被画布内核的
 * 自动保存**覆盖回去**。所以标记的写入只走画布内核（见 `addCandidateNodes` /
 * `setCandidateBoard`），本接口只负责**读**：候选清单与待选区状态。
 *
 * == 两类条目 ==
 * * `candidates` —— **未归属原图**：工作区里有、但画布上没有任何节点引用的图片文件。
 * * `board`     —— **画布待选区**：带 `onCandidateBoard` 标记的画布节点。
 */
import { Router } from "express";
import { readdir, readFile } from "@toonflow/file";
import { join } from "node:path";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { candidateMatchLabel, classifyCandidate, listCanvasCandidates } from "@/utils/workspace/canvasCandidates";

const router = Router();

type canvasNode = {
  id?: string;
  label?: string;
  data?: Record<string, unknown>;
};

/**
 * 读画布里的图片节点，区分三种归属：
 * * **资产** —— 带 `assetKind` 的节点（已归入某个资产槽位）；
 * * **待选区** —— 带 `onCandidateBoard` 的节点；
 * * 其余 —— 只是画布上的一张图（**未归属原图**，洋子口径：没被槽位采用的候选）。
 */
function readBoardState(nodes: canvasNode[]) {
  const board: { nodeId: string; path: string; label: string }[] = [];
  const assetPaths = new Set<string>();
  const boardPaths = new Set<string>();
  for (const node of nodes) {
    const data = node.data ?? {};
    const url = ((data.outputs as { image?: { value?: { url?: string } } } | undefined)?.image?.value?.url) ?? "";
    const path = url.split("\\").join("/");
    if (!path) continue;
    // 资产节点（`assetKind` 存在）才算已归属为资产。
    if (typeof data.assetKind === "string" && data.assetKind) assetPaths.add(path);
    if (data.onCandidateBoard === true && node.id) {
      boardPaths.add(path);
      board.push({ nodeId: node.id, path, label: typeof node.label === "string" ? node.label : path });
    }
  }
  return { board, assetPaths, boardPaths };
}

export default router.post("/", validateFields({
  directory: z.string().min(1).max(4096),
}, "body"), async (req, res) => {
  const { directory: root } = await u.workspaceFile.resolveWorkspaceFile(req, req.body.directory as string, "");

  const canvasFiles = (await readdir(root, { withFileTypes: true }).catch(() => []))
    .filter(entry => entry.isFile() && entry.name.endsWith(".json"))
    .map(entry => entry.name);

  const board: { nodeId: string; path: string; label: string }[] = [];
  const assetPaths = new Set<string>();
  const boardPaths = new Set<string>();
  for (const name of canvasFiles) {
    let parsed: { toonflowCanvas?: boolean; nodes?: canvasNode[] } | null = null;
    try {
      parsed = JSON.parse(await readFile(join(root, name), "utf-8") as string);
    } catch {
      continue;
    }
    if (parsed?.toonflowCanvas !== true) continue;
    const state = readBoardState(parsed.nodes ?? []);
    board.push(...state.board);
    for (const path of state.assetPaths) assetPaths.add(path);
    for (const path of state.boardPaths) boardPaths.add(path);
  }

  // 未归属原图 = 工作区里的图，减去「已归为资产」的、减去「在画布待选区」的。
  // 注意：**移出待选区的图仍算未归属** —— 它在画布上只是张普通图，没归入任何资产槽位，
  // 所以还能再放回待选区（闭环），而不是消失在资产库视野之外。
  const candidates = await listCanvasCandidates(root, new Set([...assetPaths, ...boardPaths]));
  res.json(success({
    candidates,
    board: board.map(item => {
      const name = item.path.split("/").pop() ?? item.path;
      const matchType = classifyCandidate(name);
      return { ...item, name, matchType, matchLabel: candidateMatchLabel(matchType) };
    }),
    total: candidates.length,
    boardCount: board.length,
  }));
});
