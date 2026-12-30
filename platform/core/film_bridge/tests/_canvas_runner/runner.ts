/**
 * P2-08 · 画布契约回归 —— **观测器**（不是断言器）。
 *
 * 职责边界
 * --------
 * 本脚本只做一件事：**驱动上游真实模块，把观测结果吐成 JSON**。
 * 断言（oracle）全部放在 Python 侧 `test_canvas_contract_regression.py`，
 * 因为 §6.5 的期望值是「一条一条可读的表」，放在测试里更好核对。
 *
 * 被测对象是**上游未改写的真实实现**（P1-07 §4.1.1 的 T-A 手段）：
 *   - packages/nodeScaffold/src/connection.ts   （类型判定 / 连线校验）
 *   - packages/nodeScaffold/src/values.ts       （值级校验）
 *   - packages/nodeScaffold/src/nodeInputs.ts   （上游输出读取 / 边聚合）
 *   - packages/tools/canvas/src/runtime.ts       （18 个操作的定义与 schema）
 *   - apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts （读侧实现）
 *   - apps/web/src/pages/workspace/canvasFile.ts（画布文件格式）
 *
 * 本脚本**只读**上游，不写入 `toonflow/` 任何文件。
 *
 * 运行方式（由 Python 测试驱动）：
 *   TF_BASE=<仓库根>/toonflow bun runner.ts
 */
const BASE = process.env.TF_BASE!;

type Obs = Record<string, unknown>;
const obs: Obs = {};
const errors: Record<string, string> = {};

async function probe(id: string, fn: () => unknown | Promise<unknown>) {
  try {
    obs[id] = await fn();
  } catch (error) {
    errors[id] = String(error instanceof Error ? error.message : error).slice(0, 400);
  }
}

// ---------------------------------------------------------------------------
// 夹具
// ---------------------------------------------------------------------------
const handle = (id: string, type: "source" | "target", dataType: string | string[]) => ({
  id,
  type,
  dataType,
});

const node = (id: string, handles: any[], outputs?: any) => ({
  id,
  type: "mockNode",
  position: { x: 0, y: 0 },
  data: { label: id, handles, ...(outputs ? { outputs } : {}) },
});

const edge = (id: string, source: string, target: string, sourceHandle: string, targetHandle: string) => ({
  id,
  source,
  target,
  sourceHandle,
  targetHandle,
});

const textNode = (id = "A") =>
  node(id, [handle("text", "source", "STRING"), handle("in", "target", ["VIDEO", "IMAGE", "STRING", "FILE"])], {
    text: { dataType: "STRING", value: "hello" },
  });

const imageNode = (id = "B") => node(id, [handle("out", "source", "IMAGE"), handle("in", "target", "IMAGE")]);

function makeCanvas(nodes: any[], edges: any[]) {
  return {
    nodeLookup: { value: new Map(nodes.map((n: any) => [n.id, n])) },
    nodes: { value: nodes },
    getEdges: { value: edges },
  };
}

// ---------------------------------------------------------------------------
// 载入上游模块
// ---------------------------------------------------------------------------
const connection = await import(`${BASE}/packages/nodeScaffold/src/connection.ts`);
const values = await import(`${BASE}/packages/nodeScaffold/src/values.ts`);
const nodeInputs = await import(`${BASE}/packages/nodeScaffold/src/nodeInputs.ts`);
const canvasRuntime = await import(`${BASE}/packages/tools/canvas/src/runtime.ts`);
const canvasQueries = await import(`${BASE}/apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts`);
const canvasFile = await import(`${BASE}/apps/web/src/pages/workspace/canvasFile.ts`);

const { isTypeCompatible, validateConnection } = connection;
const { isNodeOutput } = values;
const { canvasOperations, canvasSchemas, isNodeToolAllowed } = canvasRuntime;

// ---------------------------------------------------------------------------
// RC-04  useNodeInputs 导出契约
// ---------------------------------------------------------------------------
await probe("RC-04", () => {
  const api = nodeInputs.useNodeInputs(makeCanvas([textNode()], []));
  return {
    api: Object.keys(api).sort(),
    useNodeToolsIsUseNodeInputs: nodeInputs.useNodeTools === nodeInputs.useNodeInputs,
    aliasEquals: (nodeInputs as any).useNodeTools === (nodeInputs as any).useNodeInputs,
  };
});

// ---------------------------------------------------------------------------
// RC-05  边聚合口径
// ---------------------------------------------------------------------------
await probe("RC-05", () => {
  const edges = [edge("e1", "A", "T", "text", "in"), edge("e2", "B", "T", "text", "in"), edge("e3", "A", "T", "text", "in")];
  const canvas = makeCanvas([textNode("A"), textNode("B"), node("T", [handle("in", "target", "STRING")])], edges);
  const api = nodeInputs.useNodeInputs(canvas);
  const grouped = api.getTargetEdges("T");
  const symbols = Object.getOwnPropertySymbols(canvas).map(String);
  return {
    ids: grouped.map((e: any) => e.id),
    count: grouped.length,
    sharedSymbol: symbols.includes("Symbol(toonflow.targetEdges)"),
    symbols,
  };
});

// ---------------------------------------------------------------------------
// RC-06  画布文件格式
// ---------------------------------------------------------------------------
await probe("RC-06", async () => {
  const files = {
    readText: async (_path: string, maxBytes?: number) => {
      const content = JSON.stringify({
        toonflowCanvas: true,
        nodes: [{ id: "n1" }],
        edges: [],
        viewport: { x: 0, y: 0, zoom: 1 },
      });
      return maxBytes ? content.slice(0, maxBytes) : content;
    },
  };
  const bad = {
    readText: async () => JSON.stringify({ nodes: [], edges: [], viewport: { x: 0, y: 0, zoom: 1 } }),
  };
  return {
    valid: await canvasFile.isCanvasFile(files as any, "画布1.json"),
    invalid: await canvasFile.isCanvasFile(bad as any, "画布2.json"),
  };
});

// ---------------------------------------------------------------------------
// RC-07  canvasOperations 规模与分类
// ---------------------------------------------------------------------------
await probe("RC-07", () => {
  const names = canvasOperations.map((op: any) => op.name);
  const reads = ["getCanvas", "findCanvasNodes", "getCanvasNodes", "getCanvasEdges", "getNodeTools"];
  return {
    operationCount: canvasOperations.length,
    schemaCount: Object.keys(canvasSchemas).length,
    names,
    readNames: names.filter((n: string) => reads.includes(n)),
    writeNames: names.filter((n: string) => !reads.includes(n)),
  };
});

// ---------------------------------------------------------------------------
// RC-09  节点函数命名空间
// ---------------------------------------------------------------------------
await probe("RC-09", () => {
  const accept = (name: string) => {
    try {
      canvasSchemas.nodeTools.parse({ canvasId: "c1", nodeId: "n1", name, args: {} });
      return true;
    } catch {
      return false;
    }
  };
  return {
    ok: accept("node:generateImage"),
    noPrefix: accept("generateImage"),
    uppercase: accept("node:Generate"),
    underscore: accept("node:generate_image"),
    hyphen: accept("node:generate-image"),
    max64: accept("node:" + "a".repeat(64)),
    max65: accept("node:" + "a".repeat(65)),
  };
});

// ---------------------------------------------------------------------------
// RC-10  参数 schema 生成口径
// ---------------------------------------------------------------------------
await probe("RC-10", async () => {
  const scaffold = await import(`${BASE}/packages/nodeScaffold/src/nodeTools.ts`);
  const z = (scaffold as any).z;
  const generated = z.toJSONSchema(canvasSchemas.getCanvasNodes, { io: "input", target: "draft-07" });
  const op = canvasOperations.find((o: any) => o.name === "getCanvasNodes")!;
  return {
    schema: generated.$schema,
    additionalProperties: generated.additionalProperties,
    required: generated.required,
    nodeIdsMaxItems: generated.properties?.nodeIds?.maxItems,
    textLimitMaximum: generated.properties?.textLimit?.maximum,
    fieldEnum: generated.properties?.fields?.items?.enum,
    operationParametersIsSchema: typeof (op as any).parameters === "object" && (op as any).parameters !== null,
  };
});

// ---------------------------------------------------------------------------
// RT-01 ~ RT-06  类型兼容
// ---------------------------------------------------------------------------
await probe("RT-01", () => ({
  compatible: isTypeCompatible("STRING", ["VIDEO", "IMAGE", "STRING", "FILE"]),
}));
await probe("RT-02", () => ({ compatible: isTypeCompatible("STRING", "IMAGE") }));
await probe("RT-03", () => ({
  sourceWildcard: isTypeCompatible("*", "IMAGE"),
  targetWildcard: isTypeCompatible("IMAGE", "*"),
}));
await probe("RT-04", () => ({
  comma: isTypeCompatible("IMAGE,STRING", "STRING"),
  array: isTypeCompatible(["IMAGE", "STRING"], "STRING"),
}));
await probe("RT-05", () => ({
  a: isTypeCompatible("STRING", "IMAGE"),
  b: isTypeCompatible("IMAGE", "STRING"),
}));
await probe("RT-06", () => ({
  emptyString: isTypeCompatible("", "IMAGE"),
  emptyArray: isTypeCompatible([], "IMAGE"),
}));

// ---------------------------------------------------------------------------
// RT-07 / RT-08  连线校验
// ---------------------------------------------------------------------------
await probe("RT-07", () => {
  const sourceNode = textNode("A");
  const targetNode = node("A", [handle("in", "target", "STRING")]);
  const result = validateConnection(
    { source: "A", target: "A", sourceHandle: "text", targetHandle: "in" } as any,
    { sourceNode, targetNode, sourcePosition: null, targetPosition: null } as any,
  );
  return { result };
});

await probe("RT-08", () => {
  const sourceNode = textNode("A");
  const targetNode = node("B", [handle("in", "target", "STRING")]);
  const wrongDirection = validateConnection(
    { source: "A", target: "B", sourceHandle: "in", targetHandle: "in" } as any,
    { sourceNode, targetNode, sourcePosition: null, targetPosition: null } as any,
  );
  const wrongTargetHandle = validateConnection(
    { source: "A", target: "B", sourceHandle: "text", targetHandle: "out" } as any,
    { sourceNode, targetNode, sourcePosition: null, targetPosition: null } as any,
  );
  const ok = validateConnection(
    { source: "A", target: "B", sourceHandle: "text", targetHandle: "in" } as any,
    { sourceNode, targetNode, sourcePosition: null, targetPosition: null } as any,
  );
  return { wrongDirection, wrongTargetHandle, ok };
});

// ---------------------------------------------------------------------------
// RT-09  值级校验
// ---------------------------------------------------------------------------
await probe("RT-09", () => ({
  string: isNodeOutput({ dataType: "STRING", value: "x" }),
  boolean: isNodeOutput({ dataType: "BOOLEAN", value: true }),
  int: isNodeOutput({ dataType: "INT", value: 3 }),
  intUnsafe: isNodeOutput({ dataType: "INT", value: Number.MAX_SAFE_INTEGER + 2 }),
  float: isNodeOutput({ dataType: "FLOAT", value: 1.5 }),
  floatNaN: isNodeOutput({ dataType: "FLOAT", value: Number.NaN }),
  image: isNodeOutput({ dataType: "IMAGE", value: { url: "http://x/a.png", mimeType: "image/png" } }),
  imageBadMime: isNodeOutput({ dataType: "IMAGE", value: { url: "http://x/a.png", mimeType: "video/mp4" } }),
  file: isNodeOutput({ dataType: "FILE", value: { url: "http://x/a.bin", mimeType: "application/octet-stream" } }),
  fileBadMime: isNodeOutput({ dataType: "FILE", value: { url: "http://x/a.bin", mimeType: "notamime" } }),
  unknownType: isNodeOutput({ dataType: "WHATEVER", value: 1 }),
}));

// ---------------------------------------------------------------------------
// RT-10 ~ RT-13 / RT-19  上游输出读取
// ---------------------------------------------------------------------------
await probe("RT-10", () => {
  const source = node("A", [handle("text", "source", "STRING")], { text: { dataType: "STRING", value: "hello" } });
  const target = node("T", [handle("in", "target", "STRING")]);
  const values2 = nodeInputs.getTargetValues("T", "in", [source, target] as any, [
    edge("e1", "A", "T", "text", "in"),
  ] as any);
  const raw = nodeInputs.getSourceValue("A", "text", [source] as any);
  return {
    targetValues: values2,
    targetValueKeys: values2.length ? Object.keys(values2[0]).sort() : [],
    sourceValue: raw,
    sourceValueKeys: raw ? Object.keys(raw).sort() : [],
  };
});

await probe("RT-11", () => {
  const source = node("A", [handle("text", "source", "STRING")]);   // 没有 outputs
  const target = node("T", [handle("in", "target", "STRING")]);
  let threw = false;
  let values2: any = null;
  try {
    values2 = nodeInputs.getTargetValues("T", "in", [source, target] as any, [
      edge("e1", "A", "T", "text", "in"),
    ] as any);
  } catch (error) {
    threw = true;
  }
  return {
    threw,
    values: values2,
    keys: values2 && values2.length ? Object.keys(values2[0]).sort() : [],
    valueIsUndefined: values2 && values2.length ? values2[0].value === undefined : null,
    dataType: values2 && values2.length ? values2[0].dataType : null,
    source: values2 && values2.length ? values2[0].source : null,
    sourceHandle: values2 && values2.length ? values2[0].sourceHandle : null,
  };
});

await probe("RT-12", () => {
  const nodes = [node("A", [handle("text", "source", "STRING")], { text: { dataType: "INT", value: 1 } })];
  try {
    nodeInputs.getSourceValue("A", "text", nodes as any);
    return { threw: false };
  } catch (error) {
    return { threw: true, message: String((error as Error).message) };
  }
});

await probe("RT-13", () => {
  const source = node("A", [handle("text", "source", "STRING")], { text: { dataType: "STRING", value: "v" } });
  const target = node("T", [handle("in", "target", "IMAGE")]);
  const values2 = nodeInputs.getTargetValues("T", "in", [source, target] as any, [
    edge("e1", "A", "T", "text", "in"),
  ] as any);
  return { count: values2.length, values: values2 };
});

await probe("RT-19", () => {
  const missing = node("A", [handle("text", "source", "STRING")]);
  const degraded = nodeInputs.getTargetValues("T", "in", [missing, node("T", [handle("in", "target", "STRING")])] as any, [
    edge("e1", "A", "T", "text", "in"),
  ] as any);
  const incompatible = node("B", [handle("text", "source", "STRING")], { text: { dataType: "STRING", value: "v" } });
  const skipped = nodeInputs.getTargetValues("T", "in", [incompatible, node("T", [handle("in", "target", "IMAGE")])] as any, [
    edge("e2", "B", "T", "text", "in"),
  ] as any);
  const bad = node("C", [handle("text", "source", "STRING")], { text: { dataType: "INT", value: 1 } });
  let threw = false;
  let message = "";
  try {
    nodeInputs.getTargetValues("T", "in", [bad, node("T", [handle("in", "target", "STRING")])] as any, [
      edge("e3", "C", "T", "text", "in"),
    ] as any);
  } catch (error) {
    threw = true;
    message = String((error as Error).message);
  }
  return {
    degraded,
    degradedValueIsUndefined: degraded.length ? degraded[0].value === undefined : null,
    degradedKeys: degraded.length ? Object.keys(degraded[0]).sort() : [],
    skipped,
    threw,
    message,
  };
});

// ---------------------------------------------------------------------------
// RQ-01 ~ RQ-06 / RQ-08 / RQ-14 / RQ-16  读侧返回结构
// ---------------------------------------------------------------------------
const nodeToolInfo = {
  nodeId: "A",
  name: "node:setText",
  description: "设置文本",
  parameters: { type: "object", properties: { text: { type: "string" } }, required: ["text"] },
};

function makeQuerySource(nodes: any[], edges: any[], overrides: any = {}) {
  return {
    nodes: () => nodes,
    edges: () => edges,
    findNode: (id: string) => nodes.find((n: any) => n.id === id),
    viewport: () => ({ x: 0, y: 0, zoom: 1 }),
    selectedCount: () => 0,
    nodeRevision: () => 1,
    edgeRevision: () => 1,
    canvases: async () => [{ id: "c1", name: "画布1" }],
    nodeTypes: () => [{ type: "mockNode", label: "模拟节点" }],
    nodeTools: () => ({
      tools: [nodeToolInfo],
      version: 1,
      list: function* () { yield nodeToolInfo; },
      call: async () => ({}),
    }),
    nodeToolPermissions: () => ({
      allowImage: true,
      allowVideo: true,
      allowAudio: true,
      imageToolNames: [],
      videoToolNames: [],
      audioToolNames: [],
    }),
    ...overrides,
  };
}

await probe("RQ-01", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const result = await read({ name: "getCanvas", args: {} } as any, "c1", new AbortController().signal);
  return { result, keys: Object.keys((result as any).data ?? result).sort() };
});

await probe("RQ-02", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const result = await read({ name: "findCanvasNodes", args: {} } as any, "c1", new AbortController().signal);
  return { result };
});

await probe("RQ-03", async () => {
  const nodes = [
    node("A", [handle("text", "source", "STRING")], { text: { dataType: "STRING", value: "v" } }),
  ];
  const read = canvasQueries.createCanvasQueries(makeQuerySource(nodes, []) as any);
  const result = await read(
    { name: "getCanvasNodes", args: { nodeIds: ["A"], fields: ["label", "type", "position", "ports", "data", "outputs"] } } as any,
    "c1",
    new AbortController().signal,
  );
  return { result };
});

await probe("RQ-04", async () => {
  const edges = [edge("e1", "A", "B", "text", "in")];
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A"), imageNode("B")], edges) as any);
  const result = await read({ name: "getCanvasEdges", args: {} } as any, "c1", new AbortController().signal);
  return { result };
});

await probe("RQ-05", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const result = await read({ name: "getNodeTools", args: { nodeIds: ["A"] } } as any, "c1", new AbortController().signal);
  return { result };
});

await probe("RQ-06", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const result = await read({ name: "getCanvasNodes", args: { nodeIds: ["A"] } } as any, "c1", new AbortController().signal);
  const text = JSON.stringify(result);
  return { bytes: new TextEncoder().encode(text).length };
});

await probe("RQ-07", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const signal = new AbortController().signal;
  let illegal = "";
  let stale = "";
  try {
    await read({ name: "getCanvasNodes", args: { nodeIds: ["A"], cursor: "not-a-cursor" } } as any, "c1", signal);
  } catch (error) {
    illegal = String((error as Error).message);
  }
  // 构造一个「形状合法但内容对不上」的游标 → 触发「画布或查询已变化」
  const bogus = JSON.stringify([crypto.randomUUID(), "c1", 1, "0".repeat(64), 0, "getCanvasNodes"]);
  try {
    await read({ name: "getCanvasNodes", args: { nodeIds: ["A"], cursor: bogus } } as any, "c1", signal);
  } catch (error) {
    stale = String((error as Error).message);
  }
  return { illegal, stale, bogus };
});

await probe("RQ-08", async () => {
  const read = canvasQueries.createCanvasQueries(makeQuerySource([textNode("A")], []) as any);
  const result = await read({ name: "getNodeTools", args: { nodeIds: ["A"] } } as any, "c1", new AbortController().signal);
  return { result };
});

// ---------------------------------------------------------------------------
// RQ-13  权限白名单实际语义
// ---------------------------------------------------------------------------
await probe("RQ-13", () => {
  const perms = {
    allowImage: false,
    allowVideo: true,
    allowAudio: true,
    imageToolNames: ["generateImage"],
    videoToolNames: [],
    audioToolNames: [],
  };
  return {
    generateImage: isNodeToolAllowed("node:generateImage", perms as any),
    plainTool: isNodeToolAllowed("node:setText", perms as any),
    videoTool: isNodeToolAllowed("node:generateVideo", perms as any),
  };
});

// ---------------------------------------------------------------------------
// RQ-14  64 KiB 上限分支不可达（§4.3 D-2）
// ---------------------------------------------------------------------------
await probe("RQ-14", async () => {
  const signal = new AbortController().signal;
  const variants: Record<string, any> = {};

  const run = async (key: string, source: any, request: any) => {
    const read = canvasQueries.createCanvasQueries(source as any);
    try {
      const result = await read(request as any, "c1", signal);
      const body = (result as any).data ?? result;
      variants[key] = {
        threw: null,
        bytes: new TextEncoder().encode(JSON.stringify(body)).length,
        hasMore: body.hasMore === true,
      };
    } catch (error) {
      variants[key] = { threw: String((error as Error).message), bytes: 0, hasMore: false };
    }
  };

  // ① 20 节点 × 大 outputs
  const bigOutputs = Array.from({ length: 20 }, (_, i) =>
    node("N" + i, [handle("out", "source", "STRING")], {
      out: { dataType: "STRING", value: "x".repeat(20000) },
    }),
  );
  await run("bigOutputs", makeQuerySource(bigOutputs, []), {
    name: "getCanvasNodes",
    args: { nodeIds: bigOutputs.map((n: any) => n.id), fields: ["outputs"] },
  });

  // ② path 直取大字段
  const oneBig = [node("P1", [handle("out", "source", "STRING")], { out: { dataType: "STRING", value: "y".repeat(50000) } })];
  await run("pathDirect", makeQuerySource(oneBig, []), {
    name: "getCanvasNodes",
    args: { nodeIds: ["P1"], path: ["outputs", "out", "value"] },
  });

  // ③ 100 节点长标签（findCanvasNodes 的 limit 上限是 100；getCanvasNodes 单次最多 20 个 nodeIds）
  const longLabels = Array.from({ length: 100 }, (_, i) => {
    const n = node("L" + i, [handle("out", "source", "STRING")]);
    n.data.label = "标".repeat(512);
    return n;
  });
  await run("longLabels", makeQuerySource(longLabels, []), {
    name: "findCanvasNodes",
    args: { limit: 100 },
  });

  // ④ 200 条边
  const manyEdges = Array.from({ length: 200 }, (_, i) => edge("e" + i, "A", "B", "text", "in"));
  await run("manyEdges", makeQuerySource([textNode("A"), imageNode("B")], manyEdges), {
    name: "getCanvasEdges",
    args: {},
  });

  // ⑤ 20 个大工具
  const bigTools = Array.from({ length: 20 }, (_, i) => ({
    nodeId: "A",
    name: "node:tool" + i,
    description: "d".repeat(2000),
    parameters: { type: "object", properties: { p: { type: "string", description: "z".repeat(2000) } } },
  }));
  await run("bigTools", makeQuerySource([textNode("A")], [], {
    nodeTools: () => ({
      tools: bigTools,
      version: 1,
      list: function* () { yield* bigTools; },
      call: async () => ({}),
    }),
  }), { name: "getNodeTools", args: { nodeIds: ["A"] } });

  const bytes = Object.values(variants).map((v: any) => v.bytes as number);
  const threw64 = Object.entries(variants).filter(([, v]: any) => String(v.threw || "").includes("64 KiB"));
  return {
    variants,
    maxBytes: Math.max(...bytes),
    threw64: threw64.map(([k]) => k),
    anyHasMore: Object.values(variants).some((v: any) => v.hasMore === true),
  };
});

// ---------------------------------------------------------------------------
// RQ-15  单项超预算的触发点（仅 getNodeTools）
// ---------------------------------------------------------------------------
await probe("RQ-15", async () => {
  const signal = new AbortController().signal;
  const huge = [{
    nodeId: "A",
    name: "node:huge",
    description: "d".repeat(1000),
    parameters: {
      type: "object",
      properties: Object.fromEntries(
        Array.from({ length: 40 }, (_, i) => ["p" + i, { type: "string", description: "z".repeat(3000) }]),
      ),
    },
  }];
  const source = makeQuerySource([textNode("A")], [], {
    nodeTools: () => ({
      tools: huge,
      version: 1,
      list: function* () { yield* huge; },
      call: async () => ({}),
    }),
  });
  const read = canvasQueries.createCanvasQueries(source as any);
  try {
    const result = await read({ name: "getNodeTools", args: { nodeIds: ["A"] } } as any, "c1", signal);
    return { threw: null, bytes: new TextEncoder().encode(JSON.stringify(result)).length };
  } catch (error) {
    return { threw: String((error as Error).message), bytes: 0 };
  }
});

console.log(JSON.stringify({ meta: { bun: process.versions.bun, base: BASE }, obs, errors }, null, 1));
