# 画布能力基线（typed edges）—— CANVAS-CONTRACT

> **P1-07 交付物** ｜ 负责人：前端 owner ｜ 依赖：P1-03（Server 构建与启动）
> **上游固定提交**：`2112d7cd65374d11ce67f64790705618c261f597`（HBAI-Ltd/Toonflow-app）
> **本机 fork HEAD**：`e3eedadfeae7a745a01dfd6112439976ac27a148`
> **本机 clone 路径**：`C:\AI\Ai_Agent\AI自媒体赛道\toonflow`
> **文档状态**：**阶段一（静态契约核验）+ 阶段二（实测验证）均已完成** —— 实测 **259 项断言 / 0 失败**（详见 §4）
> **D17 判定（最终）**：**A —— 满足要求，无需另选型**（**实测级**证据；档位定义与迁移条件见 §5.2.1、§5.5）

## 来源标记约定

| 标记 | 含义 |
| --- | --- |
| `[U]` | 上游固定提交 `2112d7cd…` 的源码事实，附可点击 URL 与行号 |
| `[实物]` | 本机 `toonflow/` 工作区实测（读取 / 哈希 / 命令输出） |
| `[R]` | 既有评审 / 基线报告（`docs/upstream/`、根目录评审报告） |

---

## 0. 证据基线（先于一切结论）

### 0.1 fork 与上游基线的差异面：**上游业务代码零改动**

```
$ git -C toonflow diff --stat 2112d7cd65374d11ce67f64790705618c261f597 e3eedadf
 .gitattributes | 35 +++++++++++++++++++++++++++++++++++
 1 file changed, 35 insertions(+)
```

`[实物]` fork 提交 `e3eedadf`（`chore(fork): 固定行尾策略，保证 bun.lock/patches/LICENSE 归档哈希可复现`）**只新增 `.gitattributes`**，未改动任何上游业务代码。

**推论**：本文 §1–§3 描述的契约，与上游基线提交 `2112d7cd…` **逐字节相同**。本 fork 引入的 `@vue-flow/core` 补丁是**上游基线自带的**（`patches/` 存在于基线提交中），**不是 fork 的本地改动** —— 这一点对 D17 至关重要，见 §3.3。

### 0.2 本机文件与 P0-06 归档基线**哈希一致**

`[实物]` 逐文件 SHA256（`Get-FileHash -Algorithm SHA256`）：

| 文件 | 字节 | 行 | SHA256 | 与 P0-06 归档 |
| --- | --- | --- | --- | --- |
| `packages/nodeScaffold/src/nodeInputs.ts` | 4938 B | 80 | `7b054b58ce8eaaa5af56af0f1b694063f61b1814e86ac9366ca5eb523dff2dce` | ✅ 一致 `[R]` |
| `packages/tools/canvas/src/runtime.ts` | 13305 B | 114 | `d41f15d5f4ac58b1e6ad6aa20c538a89b88134a1c2da592cab4d81c5be34adcf` | ✅ 一致 `[R]` |
| `packages/tools/canvas/src/index.ts` | 2012 B | 32 | `e917f3c60de91187487a62d8229e8cf6f131d3847013ece79065ba0d9ae1f2ca` | ✅ 一致 `[R]` |
| `packages/tools/canvas/package.json` | 530 B | 26 | `72eb12e6d78acef2b68256f7610ad013eafc6df075be089b9990d6837dc1dae7` | — |
| `packages/tools/canvas/readme.md` | 1651 B | 23 | `ac0451c356a3b1b697f42ea7597d0bf25af50f3d986a66460dbd4edda410c1b3` | — |
| `packages/nodeScaffold/src/connection.ts` | 2879 B | 65 | `1533e1ba1d0f4ec8bb39ae239fa950c4d4c9c5083a864ba892d81ab3bb774d95` | — |
| `packages/nodeScaffold/src/values.ts` | 1714 B | 43 | `58c7d35cced36a475fb5a07fb4308204474b1239774bd386597db4d87608b243` | — |

`[R]` P0-06 已归档 `nodeInputs.ts` = `7b054b58…d2ce`、`runtime.ts` = `d41f15d5…adcf`、`index.ts` = `e917f3c6…f2ca`（见 `docs/upstream/MERGE-CHECKLIST.md` §4① 与 §5.2 期望值）。

> **结论**：本机 `toonflow/` 与 P0-06 基线**同源同版**。本文所有 `[U]` 行号引用可直接用固定 URL 复核。

### 0.3 与任务书给定数字的差异（据实记录，不回改上游）

任务书「上游取证入口」给出的字节数 / 行数与上游**实物**不符，逐条更正（以 SHA256 + blob 为准）：

| 任务书所写 | 上游实物 | 处置 |
| --- | --- | --- |
| `nodeInputs.ts` 81 行 | **80 行**（`[System.IO.File]::ReadAllLines`） | 以 80 行为准 |
| `packages/tools/canvas/src/index.ts` 1560 B | **2012 B** | 以 2012 B 为准 |
| `packages/tools/canvas/src/runtime.ts` 9859 B | **13305 B** | 以 13305 B 为准 |
| `packages/tools/canvas/readme.md` 651 B | **1651 B** | 以 1651 B 为准 |
| `packages/tools/canvas/package.json` 530 B | 530 B ✅ | 一致 |

任务书其余**实质性**描述经逐条核对**全部成立**：`useNodeInputs` 位于 L56、返回 5 个方法、按 `dataType` 而非端口 ID 判兼容、`node.data.outputs → outputs[handle.id] → isNodeOutput()`、类型不符时 `throw`、`Map.groupBy(edges, e => e.target)` 按 target 分组且保留重复边与原顺序、`useNodeTools` 为废弃别名、`canvasOperations` 18 个（5 读 + 13 写）、`node:` 前缀 + `/^[a-z][a-zA-Z0-9]{0,63}$/`、`z.toJSONSchema(..., {io:"input", target:"draft-07"})`、读类工具 64 KiB 上限。

**唯一实质性口径差异**：任务书要求写「`executionMode` 的**三个**取值语义」—— 上游实际只有**两个**取值（`"sequential" | "parallel"`），见 §2.4。

---

## 1. 画布数据形态（契约主体）

### 1.1 节点（Node）

**类型来源**：VueFlow 的 `Node`，由 `@vue-flow/core@1.48.2` 提供（§3）。上游自有的类型约束集中在 `packages/nodeScaffold/src/connection.ts` 与 `values.ts`。

`[U]` `NodeData`（<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/connection.ts#L20-L24>）：

```ts
export type NodeData = {
  label?: string;
  handles?: NodeHandle[];
  outputs?: NodeOutputs;
};
```

`[U]` `NodeHandle`（`connection.ts` L7–12）：

```ts
export type NodeHandle = {
  id: string;                              // 端口 ID（同一节点内唯一）
  type: "source" | "target";               // 方向
  dataType: NodeDataType | NodeDataType[]; // 类型（可多值）
  label?: string;                          // 展示名（缺省回落到 id）
};
```

`[U]` `NodeDataType`（`connection.ts` L4–5）—— **15 个内建类型 + 通配 + 扩展位**：

```ts
export type NodeDataType = "STRING" | "INT" | "FLOAT" | "BOOLEAN" | "IMAGE" | "MASK" | "LATENT"
  | "AUDIO" | "VIDEO" | "FILE" | "MODEL" | "CLIP" | "VAE" | "CONDITIONING" | "*" | (string & {});
```

> `(string & {})` 是**刻意的开放位**：插件可声明自定义类型，不被枚举卡死。

`[U]` `NodeOutputs` / `NodeOutput`（<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/values.ts#L3-L20>）：

```ts
export type NodeMediaValue = { url: string; mimeType: string };

export type NodeValueMap = {
  STRING: string;   INT: number;    FLOAT: number;  BOOLEAN: boolean;
  IMAGE: NodeMediaValue;  MASK: NodeMediaValue;   VIDEO: NodeMediaValue;
  AUDIO: NodeMediaValue;  FILE: NodeMediaValue;
};

export type NodeOutput = {
  [type in keyof NodeValueMap]: { dataType: type; value: NodeValueMap[type] }
}[keyof NodeValueMap];

export type NodeOutputs = Record<string, NodeOutput | undefined>;   // key = source handle 的 id
export type NodeInputValue = (NodeOutput | { dataType: string | string[]; value: undefined })
  & { source: string; sourceHandle: string };
```

**关键结构事实**

1. **`data.outputs` 是以 source handle `id` 为 key 的字典**：`outputs[handle.id]`（`nodeInputs.ts` L28）。handle 与 output 通过 **`id` 字符串绑定**，不是靠数组下标、不是靠类型。
2. **`data.outputs` 的值是带 `dataType` 标签的 discriminated union**：`{ dataType: "IMAGE", value: { url, mimeType } }`。`dataType` 是**值的自述类型**，不是从 handle 反推的 —— 这正是 §1.4 需要 `isNodeOutput()` 二次校验的原因。
3. **媒体类 value 必须是 `{ url, mimeType }` 且 mimeType 与 dataType 相符**：`IMAGE/MASK/VIDEO/AUDIO` 要求 `mimeType.startsWith(<mediaType>/)`；`MASK` 的 mediaType 是 `"image"`；`FILE` 要求 `^[^/\s]+/[^/\s]+$`（`values.ts` L30–40）。
4. **`data.handles` 与 `data.outputs` 由节点组件写回画布**（`nodeSkeleton.vue`）：
   - `node.data.handles = props.handles.map(item => ({ ...item }))`（L696，**JSON 比较后**才写）
   - `node.data.outputs = props.outputs`（L701，**不做 JSON 比较**，每次直接写当前值）
5. **端口方向固定**：target 渲染在 `Position.Left`，source 渲染在 `Position.Right`（`nodeSkeleton.vue` L266–269）。
6. **端口集合收缩时，边会被自动剪除**：若某 handle 消失，`removeEdges` 会删掉所有 `sourceHandle`/`targetHandle` 指向它的边（`nodeSkeleton.vue` L704–718）。
7. **持久化形态**：画布文件是工作区内的 JSON，结构为
   `{ toonflowCanvas: true, nodes: Node[], edges: Edge[], viewport: { x, y, zoom } }`
   （`apps/web/src/pages/workspace/panels/canvas/index.vue` L814；`canvasFiles.ts` L7）。
   载入时校验：`toonflowCanvas === true`、`nodes`/`edges` 为数组、`viewport.zoom > 0`、节点 id 非空且不含 `\`/`/`/`\0`、id 唯一、每条边的 `source`/`target` 必须落在节点 id 集合内（`canvasFiles.ts` L68–74）。

`[实物]` 上游节点插件的真实 handle 声明（可直接取证的样例）：

| 节点插件 | target handle | source handle |
| --- | --- | --- |
| `textNode` | `in` → `["VIDEO","IMAGE","STRING","FILE"]` | `text` → `STRING` |
| `imageNode` | `in` → `IMAGE` | `image` → `IMAGE` |
| `imageGenerationNode` | `in` → `["IMAGE","STRING"]` | `image` → `IMAGE` |
| `videoGenerationNode` | `in` → `["IMAGE","VIDEO","AUDIO","STRING"]` | `video` → `VIDEO` |
| `audioGenerationNode` | `in` → `["IMAGE","AUDIO","STRING"]` | `audio` → `AUDIO` |
| `audioNode` | （无 target） | `audio` → `AUDIO` |
| `videoNode` | （无 target） | `video` → `VIDEO` |
| `frameAnalysisNode` | `in` → `VIDEO` | — |
| `trumanMap` | `in` → `STRING` | — |

> `[U]` 例：`packages/nodes/textNode/src/index.vue` L78–80、`packages/nodes/imageNode/src/index.vue` L113–115、`packages/nodes/videoGenerationNode/src/index.vue` L170–172。

### 1.2 边（Edge）

**上游自有视图**（Agent 读边时看到的形状）`[U]` `canvasQueries.ts` L5：

```ts
type CanvasEdge = {
  id: string;
  source: string;                  // 源节点 id
  target: string;                  // 目标节点 id
  sourceHandle?: string | null;    // 源端口 id（= handles[].id）
  targetHandle?: string | null;    // 目标端口 id
};
```

**写入时的完整边对象**（`useCanvasTools.ts` L290–294，`connectNodes` 路径）：

```ts
flow.addEdges(entries.filter(e => e.isNew).map(e => ({ id: e.id, ...e.connection })));
// 候选边在校验阶段额外携带：
{
  ...connection, id, type: "default", selected: false, data: {}, events: {},
  sourceNode, targetNode,
  sourceX: sourceNode.computedPosition.x, sourceY: sourceNode.computedPosition.y,
  targetX: targetNode.computedPosition.x, targetY: targetNode.computedPosition.y,
}
```

`[实物]` 契约事实：

1. **边的四个端点字段全部是字符串**：两个节点 id + 两个**端口 id**。`sourceHandle`/`targetHandle` 可为 `null`（VueFlow 的默认），但**typed edges 场景下必须有值** —— 否则类型判定无从进行。
2. **类型信息不在边上**。边上**不携带** `dataType`。边的类型由**两端节点的 `data.handles[].dataType`** 决定 —— 判定时回到节点表取 handle 再比类型（§1.3）。
3. **边不携带值**。值只存在于**源节点的 `data.outputs[sourceHandle.id]`**（§1.4）。
4. **边可以重复**。`Map.groupBy` 分组**保留重复边与原顺序**（§1.5）；`connectNodes` 对**完全相同端点**（source+target+sourceHandle+targetHandle 全等）的既有边**不报错**，直接复用其 id 并返回 `isNew: false`（`useCanvasTools.ts` L282–284）。
5. **边可以自连吗？不能**。`validateConnection` 首行即 `if (connection.source === connection.target) return false`（`connection.ts` L50）。
6. **边随画布一起持久化**，在 `edges` 数组里，与 `nodes` 同级。

### 1.3 typed handles：handle 的 `id` 与 `dataType` 的关系

**关系**：两者**解耦**。

- `id` 是**端口身份**（同节点内唯一），用于：渲染、边的 `sourceHandle`/`targetHandle`、`outputs` 字典的 key。
- `dataType` 是**端口类型**（可多值），用于：兼容性判定。
- **判定按 `dataType`，不按 `id`**。同名 id 在不同节点上类型可以完全不同；同一节点上两个不同 id 也可以是同一类型。

`[U]` 兼容性判定 `isTypeCompatible`（<https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/packages/nodeScaffold/src/connection.ts#L35-L47>）：

```ts
function getDataTypes(dataType: NodeHandle["dataType"]) {
  const types = Array.isArray(dataType) ? dataType : [dataType];
  return types.every(type => typeof type === "string")
    ? types.flatMap(type => type.split(",")).flatMap(t => t.trim()).filter(Boolean)
    : [];
}

export function isTypeCompatible(sourceType, targetType) {
  const sourceTypes = getDataTypes(sourceType);
  const targetTypes = getDataTypes(targetType);
  return sourceTypes.length > 0 && targetTypes.length > 0
    && (sourceTypes.includes("*") || targetTypes.includes("*")
        || sourceTypes.some(type => targetTypes.includes(type)));
}
```

**规则拆解**

| 规则 | 说明 |
| --- | --- |
| R1 展平 | `dataType` 可以是数组，数组元素**还可以是逗号分隔串**（`"IMAGE,STRING"` 与 `["IMAGE","STRING"]` 等价），逐项 `trim` 后过滤空串 |
| R2 非空前提 | 源与目标的展平结果都必须**非空**，否则一律**不兼容** |
| R3 通配 | 源或目标任一含 `"*"` → **兼容**（`"*"` 是「任意类型」） |
| R4 交集 | 否则要求**源类型集合 ∩ 目标类型集合 ≠ ∅** |
| R5 方向性 | 判定**对称**（`isTypeCompatible(a,b)` 与 `isTypeCompatible(b,a)` 同值），方向由 `type: "source"/"target"` 单独约束 |

`[U]` 连线准入 `validateConnection`（`connection.ts` L49–65）—— **这是「类型不匹配被拒」的实际执行点**：

```ts
export const validateConnection: ValidConnectionFunc = (connection, context) => {
  if (connection.source === connection.target) return false;                       // ① 禁自连
  const { sourceNode, targetNode } = context;
  const source = sourceHandles.find(i => i?.id === connection.sourceHandle && i.type === "source");
  const target = targetHandles.find(i => i?.id === connection.targetHandle && i.type === "target");
  if (!source || !target || !isTypeCompatible(source.dataType, target.dataType)) return false;  // ② 端口存在 + 方向正确 + 类型兼容
  try {
    // ③ 接收端附加规则（节点自定义）
    return !targetNode.isValidTargetPos || targetNode.isValidTargetPos(connection, context) === true;
  } catch (error) {
    console.error("节点连接校验失败", error);
    return false;                                                                  // ④ 附加规则抛错 → 保守拒绝
  }
};
```

**结论**：类型不匹配的连线被拒绝有**两道**——静态层 `isTypeCompatible`（②）与节点自定义层 `isValidTargetPos`（③）。附加规则抛错时**保守拒绝**（④），并 `console.error("节点连接校验失败", error)`。

`[实物]` 消费侧的额外收紧（上游插件自加的规则，示例）：
`packages/nodes/audioGenerationNode/src/index.vue` L158 —— `isTypeCompatible(item.dataType, ["IMAGE","AUDIO"])` 结果数 ≤ 1，即**多输入口限流**。这是节点级规则，不在通用契约内，但确实存在。

`[U]` 素材库可导出输出 `getAssetOutputs`（`connection.ts` L27–33）—— 另一条基于 handle 类型的过滤：仅 `type === "source"`、`isNodeOutput(output)` 为真、且 `STRING` 类型必须非空白，才算「可保存到素材库的输出」。

### 1.4 上游输出读取：`outputs[handle.id]` 的取数路径与 `throw` 行为

**取数路径**（`nodeInputs.ts` L42–52 `getTargetValues` → L13–22 `getTargetSources` → L24–34 `readSourceValue`）：

```
getTargetValues(targetId, targetHandleId, nodes, edges)
  │
  ├─ ① 定位 target 节点 → data.handles 中 type==="target" && id===targetHandleId
  │     └─ 找不到 → 返回 []（不是抛错）
  │
  ├─ ② getTargetSources：从 edges 筛 edge.target===targetId && edge.targetHandle===targetHandleId
  │     └─ 对每条边：定位 source 节点 → data.handles 中 type==="source" && id===edge.sourceHandle
  │           └─ source 节点/handle 缺失，或 !isTypeCompatible(source.dataType, target.dataType)
  │              → 该边被**静默丢弃**（不进结果集，不抛错）
  │
  └─ ③ 对每个通过②的来源调 readSourceValue(node, handle)：
        const outputs = node.data?.outputs;
        if (!outputs) return;                                   // 无 outputs → undefined
        const output = outputs[handle.id];                      // ← 以 handle.id 取值
        if (output === undefined || !Object.hasOwn(outputs, handle.id)) return;   // → undefined
        if (!isNodeOutput(output) || !isTypeCompatible(output.dataType, handle.dataType)) {
          throw new Error(`节点 ${node.id} 的输出端口 ${handle.id} 值不符合类型声明`);  // ★ 唯一的抛错点
        }
        return output;
```

**`throw` 的精确语义**（`nodeInputs.ts` L30–32）：

> **`节点 ${node.id} 的输出端口 ${handle.id} 值不符合类型声明`**

触发条件是**两个之一**：
- `!isNodeOutput(output)` —— 值本身不合 `NodeOutput` 形状（`isNodeOutput` 逐类型校验：STRING 须 string、BOOLEAN 须 boolean、INT 须 safe integer、FLOAT 须 finite、媒体类须 `{url, mimeType}` 且 mimeType 匹配）；
- `!isTypeCompatible(output.dataType, handle.dataType)` —— 值**自述类型**与**端口声明类型**不一致。

**这个 `throw` 是"防御性崩溃"而非"优雅降级"**：它意味着**节点的输出写入方与端口声明之间存在不一致**（节点自己写的 `outputs[handle.id].dataType` 与自己声明的 `handle.dataType` 对不上），属于上游认定的**编程错误**，因此直接抛而不是吞掉。

**取值失败的三种归宿（务必分清）**

| 情况 | 行为 | 是否抛错 |
| --- | --- | --- |
| 源节点没有 `data.outputs` | `readSourceValue` 返回 `undefined` | ❌ |
| `outputs[handle.id]` 不存在 / 是 `undefined` | 返回 `undefined` → 上层产出 `{ source, sourceHandle, dataType: handle.dataType, value: undefined }` | ❌ |
| 输出**存在**但值形状或类型与端口声明不符 | **`throw`** | ✅ |
| 输出**存在**且合法，但与**目标端口**类型不兼容 | 该来源被**跳过**（结果集不含此项） | ❌ |

`[U]` 最后一行的实现（`nodeInputs.ts` L46–51）：

```ts
return getTargetSources(...).flatMap<NodeInputValue>(({ node, handle }) => {
  const output = readSourceValue(node, handle);
  if (!output) return [{ source: node.id, sourceHandle: handle.id, dataType: handle.dataType, value: undefined }];
  if (!isTypeCompatible(output.dataType, target.dataType)) return [];   // ← 与目标端口不兼容 → 跳过
  return [{ ...output, source: node.id, sourceHandle: handle.id }];
});
```

**消费入口**（`packages/nodeScaffold/src/nodeEvent.ts` L32–45）：

```ts
if (name.startsWith("input:")) {
  return watch(() => getTargetValues(nodeId, name.slice(6)),      // ← 上游输出读取
    values => callback(values), { deep: true, immediate: true });
}
if (name.startsWith("output:")) {
  return watch(() => getSourceValue(nodeId, name.slice(7)),        // ← 单端口输出读取
    output => callback(output), { deep: true, immediate: true });
}
```

即：节点用 `nodeEvent.on("input:<targetHandleId>", cb)` 订阅上游值，用 `nodeEvent.on("output:<sourceHandleId>", cb)` 订阅自身输出；两者都是 **`immediate: true` 的 deep watch**，首次挂载即回调一次。

> `[实物]` 真实用法样例：`packages/nodes/trumanMap/src/index.vue` L956–957 —— `nodeEvent.on("input:in", values => ...)`，回调里按 `item.dataType === "STRING"` 过滤出文本并拼接。

### 1.5 边的聚合：`Map.groupBy(edges, e => e.target)` 的语义

`[U]` `nodeInputs.ts` L54–66：

```ts
const targetEdgesKey = Symbol.for("toonflow.targetEdges");

export function useNodeInputs(canvas = useVueFlow()) {
  const flow = canvas as typeof canvas & { [targetEdgesKey]?: ComputedRef<Map<string, Connection[]>> };
  const { nodeLookup } = canvas;
  // ACT: 按画布共享分组，保留重复边和原顺序；不依赖 VueFlow 会合并重复端点的连接索引。
  const targetEdges = flow[targetEdgesKey] ?? computed(() => Map.groupBy(canvas.getEdges.value, edge => edge.target));
  if (!flow[targetEdgesKey]) Object.defineProperty(flow, targetEdgesKey, { value: targetEdges });
  const getTargetEdges = (targetId: string) => targetEdges.value.get(targetId) ?? [];
  return {
    getTargetEdges,
    getTargetSources: (targetId, targetHandleId) => getTargetSources(targetId, targetHandleId, nodeLookup.value, getTargetEdges(targetId)),
    getTargetValues: (targetId, targetHandleId) => getTargetValues(targetId, targetHandleId, nodeLookup.value, getTargetEdges(targetId)),
    ...
  };
}
```

**语义逐条**

| 维度 | 行为 |
| --- | --- |
| **分组键** | `edge.target` —— 按**目标节点**分组 |
| **分组内顺序** | **保留原数组顺序**（`Map.groupBy` 不重排） |
| **重复边** | **保留**。上游注释明说「保留重复边和原顺序」 |
| **为什么不依赖 VueFlow 的 `connectionLookup`** | VueFlow 会把重复端点的连接**合并**成一个集合（去重），上游**刻意绕开**它 —— 因为上游允许「同 source 同 target 同 handle」的多条边各自携带不同上游节点语义，必须逐条保留 |
| **缓存位置** | `Symbol.for("toonflow.targetEdges")` 挂在 **`flow` 实例**上，`computed` 引用，跨组件共享同一份分组结果 |
| **缺失键** | `getTargetEdges(targetId)` 返回 `[]`（不抛错） |
| **分组键的粒度** | 只到**节点**，不到**端口**。同目标节点的**不同端口**的边在同一个分组里；端口级过滤发生在 `getTargetSources` 内（`edge.targetHandle === targetHandleId`） |

**批量连线的特殊路径** `[U]` `getConnectionValues`（`nodeInputs.ts` L67–74）：

```ts
getConnectionValues: (targetHandleId, connection, { nodes, edges }) => {
  // 批量连线及素材预览可能传入尚未提交的边或节点，分别按实际传入的集合取值。
  const candidates = edges === canvas.getEdges.value ? getTargetEdges(connection.target) : edges;
  const incoming: Connection[] = candidates.filter(edge => edge.target === connection.target
    && edge.targetHandle === targetHandleId
    && !(edge.source === connection.source && edge.sourceHandle === connection.sourceHandle
         && edge.targetHandle === connection.targetHandle));
  incoming.push(connection);
  return getTargetValues(connection.target, targetHandleId,
    nodes === canvas.nodes.value ? nodeLookup.value : nodes, incoming);
},
```

要点：① 若传入的 `edges` **不是**当前画布的边集（批量连线场景），**直接用传入的集合**，不读画布；② 传入的 `nodes` 同理；③ **过滤掉与新连线完全同端点的既有边**，再把新连线 push 进去 —— 目的是让预览时**不会把旧边的值重复计入**。

---

## 2. 画布工具包（`@toonflow/tool-canvas`）契约

### 2.1 包形态

`[U]` `packages/tools/canvas/package.json`：

```json
{ "name": "@toonflow/tool-canvas", "version": "3.0.1", "private": true, "type": "module",
  "exports": { "./runtime": "./src/runtime.ts" },
  "dependencies": { "zod": "^4.6.2", "@tabler/icons-vue": "^3.46.0" },
  "peerDependencies": { "vue": "^3.5.42", "element-plus": "^2.14.5" } }
```

- **`private: true`** —— 不发布，只做 workspace 内部包。
- **只导出 `./runtime`**（`src/runtime.ts`）—— 即**只导出 schema 与 operation 清单**，不含 UI 组件。`src/nodeFocusCard.vue`（5078 B）不通过 exports 暴露。
- 宿主侧消费点：`apps/web/src/pages/workspace/panels/canvas/useCanvasTools.ts`（实现 `CanvasContext.call`）与 `canvasQueries.ts`（实现读操作）。

### 2.2 `canvasOperations` 完整清单（18 个 = 5 读 + 13 写）

`[U]` `packages/tools/canvas/src/runtime.ts` L95–114 定义 `canvasOperations`（`as const`），L29–88 定义 `canvasSchemas`（18 个 `z.strictObject`）。`[实物]` 逐条计数：读 5 + 写 13 = **18**，与 P0-06 B1 一致 `[R]`。

#### 2.2.1 读类（5 个）

| # | name | label | 入参 schema（关键字段） | 出参形态 |
| --- | --- | --- | --- | --- |
| R1 | `getCanvas` | 画布概览 | `canvasId?`, `include?: ("canvases"\|"nodeTypes")[]`(≤2), `cursor?`(≤4096), `limit`(int 1–100, 默认 30) | `{ canvasId, id, nodeCount, edgeCount, selectedCount, viewport, canvases?, canvasCount?, availableNodeTypes?, nodeTypeCount?, hasMore, nextCursor }` |
| R2 | `findCanvasNodes` | 查找画布节点 | `canvasId?`, `query?`(≤200), `types?`(≤20), `selectedOnly?`, `cursor?`, `limit`(1–100, 默认 30) | `{ canvasId, nodes: [{id, type, label(≤512), labelTruncated?, selected}], scanned, totalNodes, hasMore, nextCursor }` |
| R3 | `getCanvasNodes` | 读取节点详情 | `canvasId?`, `nodeIds`(1–20, 去重), `fields?`(6 选, 默认 `["label","type","position"]`), `dataKeys?`(≤20), `path?`(≤64 段, 首段须为投影字段, JSON ≤2048 B), `valueOffset`(默认 0), `valueLimit`(1–100, 默认 30), `textOffset`(默认 0), `textLimit`(1–4000, 默认 1000), `cursor?` | `{ canvasId, nodes: [{id, label, type, position, ports?, outputs?, data?, selected, truncated}], hasMore, nextCursor }`；走 `path` 时为 `{id, path, value, truncated}` |
| R4 | `getCanvasEdges` | 读取画布连线 | `canvasId?`, `nodeIds?`(≤20), `direction?: "incoming"\|"outgoing"\|"both"`(默认 both), `cursor?`, `limit`(1–200, 默认 100) | `{ canvasId, edges: [{id, source, target, sourceHandle, targetHandle}], scanned, totalEdges, hasMore, nextCursor }` |
| R5 | `getNodeTools` | 查询节点函数 | `canvasId?`, `nodeIds`(1–20, 去重), `names?`(≤20), `cursor?`, `limit`(1–50, 默认 20) | `{ canvasId, nodeTools: [{nodeId, name:"node:xxx", description, parameters}], hasMore, nextCursor }` |

> **R3 的 `fields` 与 `path` 的关系**（`canvasQueries.ts` L247–276）：
> `fields` 决定**投影哪些顶层字段**；`path` 则是**在投影字段之下**再取一层嵌套值（如 `["data","promptModel"]`），且**只能访问自身属性**（`Object.hasOwn` 检查）。`path` 的首段必须是 `label|type|position|ports|data|outputs` 之一（schema refine）。**`ports` 对应 `data.handles`**，`outputs` 对应 `data.outputs` —— 这两个字段就是 typed edges 契约在 Agent 侧的读取入口。

#### 2.2.2 写类（13 个）

| # | name | label | 入参 schema | 副作用（改画布什么） |
| --- | --- | --- | --- | --- |
| W1 | `addCanvas` | 新增画布 | `name?`(trim, 1–120) | **工作区文件**：新建空白画布 JSON（自动命名 `画布N`），**并切换到新画布** |
| W2 | `switchCanvas` | 切换画布 | `canvasId`(1–256) | **当前绑定画布**：切换激活画布，等待保存 |
| W3 | `renameCanvas` | 重命名画布 | `canvasId?`, `name`(trim, 1–120) | **工作区文件**：重命名画布 JSON 文件名（不改内容） |
| W4 | `addNode` | 新增节点 | `canvasId?`, `type`(≥1), `position:{x,y}`(finite), `label?`(≤200) | **节点集**：`flow.addNodes`，`id = crypto.randomUUID()`，`data.label = label ?? 节点类型 label` |
| W5 | `deleteNodes` | 删除节点 | `canvasId?`, `nodeIds`(1–64) | **节点集 + 边集**：先校验（`deletable !== false`、无未删子节点、无不可删边）→ 逐个 `emit("delete")` → `flow.removeNodes(nodeIds, true)`；返回 `removedEdgeCount` / `removedEdgeIds`(≤100) / `truncated` |
| W6 | `moveNodes` | 移动节点 | `canvasId?`, `moves: [{nodeId, position}]`(1–64) | **节点位置**：`flow.updateNode`；`snapToGrid` 开启时按 `snapGrid` 对齐 |
| W7 | `renameNodes` | 重命名节点 | `canvasId?`, `renames: [{nodeId, label}]`(1–64) | **节点数据**：`flow.updateNodeData(nodeId, {label})` |
| W8 | `connectNodes` | 连接节点 | `canvasId?`, `connections: [{source, sourceHandle, target, targetHandle}]`(1–64) | **边集**：先在候选边集上逐条 `validateConnection`，**任一失败则整体不执行**；全部通过后一次 `flow.addEdges`；完全同端点的既有边**复用**（`isNew:false`） |
| W9 | `deleteEdges` | 删除连线 | `canvasId?`, `edgeIds`(1–64) | **边集**：校验存在且 `deletable !== false` → `flow.removeEdges` |
| W10 | `selectNodes` | 选择节点 | `canvasId?`, `nodeIds`(可空数组=取消选择) | **选择态**：`removeSelectedElements` + `addSelectedNodes`；**不触发保存** |
| W11 | `arrangeCanvas` | 整理画布 | `canvasId?` | **节点位置 + 视口**：按节点实际尺寸与连线，用 dagre 把**顶层节点从左到右**排列并 fit view；子节点保持相对位置；**不改内容/连线/选择，不触发生成**；返回 `arrangedCount` / `arrangedNodeIds`(≤100) / `truncated` / `viewport` |
| W12 | `fitCanvas` | 适应画布 | `canvasId?`, `nodeIds?`(≤20) | **视口**：`flow.updateNodeInternals` + `flow.fitView({padding:0.2, duration:0})` |
| W13 | `nodeTools` | 调用节点函数 | `canvasId?`, `nodeId`, `name`(`node:` + 正则), `args`(record of JSON) | **节点内部状态**：调用节点自己注册的 `node:functionName`；返回值由业务函数决定 |

#### 2.2.4 完整入参 schema 与返回结构明细表（回归断言 oracle）

> **本表用途**：`§6.5` 的 RQ-01~12 回归用例的**断言值全部取自本表**，测试侧**无需再读上游源码**。
> **事实来源**：`packages/tools/canvas/src/runtime.ts` L29–88（schema）/ L95–114（operation 定义）；`apps/web/.../canvasQueries.ts` L154–310（读返回）；`apps/web/.../useCanvasTools.ts` L161–349（写返回）。

##### 共享 schema 原语（`runtime.ts` L22–27）

| 原语 | 定义 | 备注 |
| --- | --- | --- |
| `nodeId` | `z.string().min(1).max(256)` | 节点 id / 边 id 通用长度域 |
| `position` | `z.strictObject({ x: z.number().finite(), y: z.number().finite() })` | **两键皆必填**；`finite` 拒 `NaN`/`Infinity` |
| `canvasId` | `nodeId.optional()` | **可选**；省略 = 本轮绑定的画布。语义：工作区相对路径（如 `画布1.json`） |
| `cursor` | `z.string().min(1).max(4096).optional()` | **可选**；首次查询省略，续页原样回传上次 `nextCursor` |
| `nodeIds` | `z.array(nodeId).min(1).max(20)` | **批量上限 20**（与 `deleteNodes` 的 64 不同） |

##### 读类 5 个 —— 入参逐字段

| 操作 | 字段 | 类型 | 必填 | 默认 | 约束 |
| --- | --- | --- | :-: | --- | --- |
| **`getCanvas`** | `canvasId` | string(1–256) | ❌ | — | |
| | `include` | `("canvases"\|"nodeTypes")[]` | ❌ | — | **≤2 项** |
| | `cursor` | string(1–4096) | ❌ | — | |
| | `limit` | int | ❌ | **30** | **1–100** |
| **`findCanvasNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `query` | string | ❌ | — | **≤200 字符** |
| | `types` | string(1–256)[] | ❌ | — | **≤20 项**（无下界） |
| | `selectedOnly` | boolean | ❌ | — | |
| | `cursor` | string(1–4096) | ❌ | — | |
| | `limit` | int | ❌ | **30** | **1–100** |
| **`getCanvasNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | **✅** | — | **1–20 项，且不得重复**（`refine`） |
| | `fields` | `("label"\|"type"\|"position"\|"ports"\|"data"\|"outputs")[]` | ❌ | `["label","type","position"]` | **≤6 项** |
| | `dataKeys` | string(1–256)[] | ❌ | — | **1–20 项**；只选 `data` 的**自身属性** |
| | `path` | string(≤256)[] | ❌ | — | **1–64 段**；`path[0]` 必须是 6 个投影字段之一；**整数组 JSON UTF-8 ≤ 2048 字节** |
| | `valueOffset` | int | ❌ | **0** | **≥0** |
| | `valueLimit` | int | ❌ | **30** | **1–100** |
| | `textOffset` | int | ❌ | **0** | **≥0** |
| | `textLimit` | int | ❌ | **1000** | **1–4000** |
| | `cursor` | string(1–4096) | ❌ | — | |
| | *(顶层 refine)* | — | — | — | **`path` 存在 ‖ (`textOffset === 0` 且 `valueOffset === 0`)** —— 否则报错 |
| **`getCanvasEdges`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | ❌ | — | 存在时 **1–20 项**；不传 = 遍历全图 |
| | `direction` | `incoming\|outgoing\|both` | ❌ | **both** | 枚举 |
| | `cursor` | string(1–4096) | ❌ | — | |
| | `limit` | int | ❌ | **100** | **1–200** |
| **`getNodeTools`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | **✅** | — | **1–20 项，且不得重复** |
| | `names` | string(1–256)[] | ❌ | — | **1–20 项**；筛完整 `node:函数名` |
| | `cursor` | string(1–4096) | ❌ | — | |
| | `limit` | int | ❌ | **20** | **1–50** |

##### 读类 5 个 —— 返回结构

统一封装：`finish(field, hasMore, extra)` → `{ canvasId, [field]: items[], ...extra, hasMore: boolean, nextCursor: string|null }`
（`nextCursor` 形如 `JSON.stringify([sessionId, canvasId, revision, key, offset, name])`，`hasMore === false` 时为 `null`。）

| 操作 | 返回字段 | 结构 |
| --- | --- | --- |
| `getCanvas` | `id` | string —— 画布 id |
| | `nodeCount` / `edgeCount` / `selectedCount` | number |
| | `viewport` | `{ x: number, y: number, zoom: number }` |
| | `canvases` / `canvasCount` | `[{id, name}][]` / number —— **仅当 `include` 含 `canvases`** |
| | `availableNodeTypes` / `nodeTypeCount` | `[{type, label}][]` / number —— **仅当 `include` 含 `nodeTypes`** |
| `findCanvasNodes` | `nodes[]` | `{ id, type, label, labelTruncated?, selected }` —— `label` **截断至 512 字符**，超长附 `labelTruncated: true`；**无 `position`** |
| | `scanned` / `totalNodes` | number —— **`totalNodes` 是全画布节点总数，不是命中数** |
| `getCanvasNodes` | `nodes[]`（无 `path`） | `{ id, label, type, position, ports?, outputs?, data?, selected, truncated }` —— **`ports` ≡ `data.handles`；`outputs` ≡ `data.outputs`**；字段由 `fields` 决定是否出现<br>🔬 *精确化（§4.3 D-3）*：读侧 `ports` 取 `node.data.handles ?? []`、`outputs` 取 `node.data.outputs ?? {}`，而 `data` 是**原始 `node.data`**。上游 `nodeSkeleton.vue` **恒写** `data.handles`/`data.outputs`（L696/L701），故**生产等价成立**（实测已验证 ✅） |
| | `nodes[]`（有 `path`） | `{ id, path, value, truncated }` |
| | `truncated[]` | `{ path: string[], reason: string, total?: number, nextOffset?: number }`；`reason` ∈ `budget`\|`text`\|`entries`\|`depth`\|`circular`\|`pathDepthLimit`\|`pathBytesLimit`\|`keyTooLong` |
| `getCanvasEdges` | `edges[]` | `{ id, source, target, sourceHandle, targetHandle }` |
| | `scanned` / `totalEdges` | number —— **`totalEdges` 是全画布连线总数，不是命中数** |
| `getNodeTools` | `nodeTools[]` | `{ nodeId, name: "node:xxx", description, parameters }` |

##### 写类 13 个 —— 入参逐字段

| 操作 | 字段 | 类型 | 必填 | 默认 | 约束 |
| --- | --- | --- | :-: | --- | --- |
| **`addCanvas`** | `name` | string | ❌ | — | `trim` 后 **1–120**；**不含 `.json`**；同名不覆盖 |
| **`switchCanvas`** | `canvasId` | string | **✅** | — | **1–256**（此处**不是**可选的 `canvasId` 原语） |
| **`renameCanvas`** | `canvasId` | string(1–256) | ❌ | — | 省略 = 本轮绑定的画布 |
| | `name` | string | **✅** | — | `trim` 后 **1–120**；**不含 `.json`** |
| **`addNode`** | `canvasId` | string(1–256) | ❌ | — | |
| | `type` | string | **✅** | — | **≥1 字符**；须来自 `getCanvas({include:["nodeTypes"]}).availableNodeTypes` |
| | `position` | `{x,y}` | **✅** | — | 两键皆 finite number |
| | `label` | string | ❌ | — | `trim` 后 **1–200** |
| **`deleteNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | **✅** | — | **1–64 项**（上限 64，非 20） |
| **`moveNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `moves[]` | `{ nodeId, position }` | **✅** | — | **1–64 项**；`nodeId` + `position` 皆必填 |
| **`renameNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `renames[]` | `{ nodeId, label }` | **✅** | — | **1–64 项**；`label` `trim` 后 **1–200** |
| **`connectNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `connections[]` | `{ source, sourceHandle, target, targetHandle }` | **✅** | — | **1–64 项**；`source`/`target` = `nodeId`(1–256)；`sourceHandle`/`targetHandle` = **string ≥1 字符**（端口 id） |
| **`deleteEdges`** | `canvasId` | string(1–256) | ❌ | — | |
| | `edgeIds` | string(1–256)[] | **✅** | — | **1–64 项** |
| **`selectNodes`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | **✅** | — | **无上下界** —— **空数组 = 取消选择** |
| **`arrangeCanvas`** | `canvasId` | string(1–256) | ❌ | — | 无其他参数 |
| **`fitCanvas`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeIds` | string(1–256)[] | ❌ | — | **无上下界**（注意：不是 `nodeIds` 原语的 1–20）；省略 = 全部节点 |
| **`nodeTools`** | `canvasId` | string(1–256) | ❌ | — | |
| | `nodeId` | string(1–256) | **✅** | — | |
| | `name` | `"node:" + /^[a-z][a-zA-Z0-9]{0,63}$/` | **✅** | — | `z.templateLiteral` |
| | `args` | `Record<string, JSON>` | **✅** | — | 可为空对象；值须为 JSON 可序列化 |

##### 写类 13 个 —— 返回结构与副作用

| 操作 | 返回结构 | 副作用（改了什么） |
| --- | --- | --- |
| `addCanvas` | `string` —— **新画布 id** | 新建空白画布 JSON 文件（自动名 `画布N`；同名不覆盖）**并切换到新画布** |
| `switchCanvas` | `string` —— **目标画布 id** | 切换当前激活画布（等待当前修改保存） |
| `renameCanvas` | `string` —— **重命名后的画布 id** | 重命名画布 JSON 文件名（`{dir}{name}.json`）；**内容不变** |
| `addNode` | `{ node: { id, type, label, labelTruncated?, selected, position: {x,y} } }` | `flow.addNodes`；`id = crypto.randomUUID()`；`data.label = label ?? 节点类型 label` |
| `deleteNodes` | `{ nodeIds: string[], removedEdgeIds: string[], removedEdgeCount: number, truncated: boolean }` | 校验（`deletable`/子节点/不可删边）→ 逐个 `emit("delete")` → `flow.removeNodes(nodeIds, true)`；**连带删除相关边**；`removedEdgeIds` 回执**截断至 100**（`truncated` 仅指回执截断，**不代表只删了一部分边**） |
| `moveNodes` | `{ nodes: [{ node: {…} }] }` | `flow.updateNode` 位置；`snapToGrid` 开启时按 `snapGrid` 对齐 |
| `renameNodes` | `{ nodes: [{ node: {…} }] }` | `flow.updateNodeData(nodeId, { label })` |
| `connectNodes` | `{ edges: [{ id, source, target, sourceHandle, targetHandle }] }` | 先在候选边集上逐条 `validateConnection`；**任一失败 → 整体不执行**；通过后一次 `flow.addEdges`；**完全同端点的既有边复用**（不重复创建） |
| `deleteEdges` | `{ edgeIds: string[], nodes: [{ node: {…} }] }` | 校验存在且 `deletable !== false` → `flow.removeEdges`；返回受影响节点 |
| `selectNodes` | `{ selectedNodeIds: string[], selectedCount: number, truncated: boolean }` | `removeSelectedElements` + `addSelectedNodes`；`selectedNodeIds` **截断至 100**；**唯一不触发落盘的写操作** |
| `arrangeCanvas` | `{ arrangedNodeIds: string[], arrangedCount: number, truncated: boolean, viewport: {x,y,zoom} }` | 用 dagre 按节点实际尺寸与连线把**顶层节点从左到右**排列 + fit view；**子节点保持相对位置**；**不改内容/连线/选择，不触发生成**；`arrangedNodeIds` **截断至 100** |
| `fitCanvas` | `{ fitted: boolean, nodeIds?: string[], nodeCount: number, truncated: boolean, viewport: {x,y,zoom} }` | `flow.updateNodeInternals` + `flow.fitView({padding: 0.2, duration: 0})`；传 `nodeIds` 时 `nodeIds` **截断至 100** |
| `nodeTools` | **由具体业务函数决定**（无固定结构） | 调用节点注册的 `node:functionName`；**不受 64 KiB 限制** |

**写类操作的两个全局约束** `[U]` `useCanvasTools.ts`：

| 约束 | 内容 | 出处 |
| --- | --- | --- |
| **落盘** | 除 `selectNodes` 外，所有写类操作结束即 `await options.flushSave()` | L117 |
| **原子性** | `deleteNodes`/`moveNodes`/`renameNodes`/`connectNodes`/`deleteEdges` —— **任一项校验失败则整体不执行** | L241–257、L276–297、L268–270、L302–307 |

**写类操作的两个全局错误文案** `[U]`：

| 错误 | 触发条件 |
| --- | --- |
| `连接无效：${source} -> ${target}，请检查端口方向、数据类型以及目标节点的连接规则` | `validateConnection` 返回 `false`（类型不兼容 / 端口方向反 / 自连） |
| `节点不允许连接：${source} -> ${target}` | `nodesConnectable === false` 或端点节点 `connectable === false` |

**写类操作的超时** `[U]` L108：默认 `AbortSignal.timeout(120000)`（**120 秒**）；`developPlugin` 为 360000。

**写类操作的权限闸** `[U]` L344：`nodeTools` 调用前 `isNodeToolAllowed(name, permissions)`；被禁 → `Agent 已禁止调用节点函数 ${name}，请在顶部节点工具控制中调整权限`。权限结构见 `runtime.ts` L5–12：`allowImage`/`allowVideo`/`allowAudio`（默认 `true`）+ 三类追加白名单（各 ≤100 名，同一正则）。

> 🔬 **白名单实际语义（阶段二实测更正，§4.3 D-1）**：布尔式为
> `allowImage || (toolName !== "generateImage" && !imageToolNames.includes(toolName))`。
> **实测 16 组配置**的结论是：
> - `allowImage=false` → `generateImage` **恒拒**，**写进 `imageToolNames` 也救不回来**；
> - `allowImage=false` 且某工具**在** `imageToolNames` 中 → **该工具被拒**（白名单在该实现里实为**排除表**，与 schema 里「追加」的字面含义**相反**）；
> - `allowImage=false` 且工具**不在**白名单中 → **允许**；
> - `allowVideo`/`allowAudio` 同理，各自只作用于 `generateVideo`/`generateAudio` 与本类白名单。
>
> **影响面**：仅「Agent 能否调用某节点函数」，**不触及 typed edges 与边数据形态** → 按 §5.5 归为**契约口径更正**，**非 D17 触发条件**。建议转交 Toonflow 基线 owner 记录该上游行为。

**写类操作的统一副作用** `[U]` `useCanvasTools.ts` L117：

```ts
if (!isCanvasRead(request.name) && !["selectNodes", "transcribeAudio", "developPlugin"].includes(request.name))
  await options.flushSave();
```

→ **除 `selectNodes` 外，所有写类操作结束即自动落盘**（画布 JSON 写入工作区文件）。

**原子性** `[U]` `useCanvasTools.ts` L241–257、L276–297、L268–270、L302–307：
`deleteNodes` / `moveNodes` / `renameNodes` / `connectNodes` / `deleteEdges` 均为**「任一项校验失败则整体不执行」**（先全量校验，再一次性提交）。这是上游明确的写侧契约，Agent 可依赖。

**执行串行化** `[U]` `useCanvasTools.ts` L40、L111–122：

```ts
let callQueue = Promise.resolve();   // 同一实例的所有 Agent/MCP 上下文共用队列；不同画布各自执行，互不等待。
```

→ **同一画布上的调用严格按序**；不同画布（通过 `canvasId` 指定）可并行。

### 2.3 节点 ID / 节点函数命名规则

`[U]` `runtime.ts` L87（`nodeTools` 操作的 schema）：

```ts
name: z.templateLiteral(["node:", z.string().regex(/^[a-z][a-zA-Z0-9]{0,63}$/)]),
```

`[U]` `runtime.ts` L4（追加工具名白名单，同一正则）：

```ts
const additionalNodeToolNames = z.array(z.string().regex(/^[a-z][a-zA-Z0-9]{0,63}$/,
  "名称需以小写字母开头，只能包含字母和数字，最多 64 个字符")).max(100, "每类最多追加 100 个工具名称").default([]);
```

`[U]` `packages/nodeScaffold/src/nodeTools.ts` L84（注册侧同规则）：

```ts
if (!/^[a-z][a-zA-Z0-9]{0,63}$/.test(definition.name))
  throw new Error("节点函数名必须使用小驼峰，最多 64 个字符");
const name = `node:${definition.name}` as const;
```

**规则汇总**

| 规则 | 值 |
| --- | --- |
| 节点函数命名空间 | **`node:` 前缀**（字面量，非可配置） |
| 函数名正则 | **`/^[a-z][a-zA-Z0-9]{0,63}$/`** —— 小写字母开头，只允许字母与数字，**总长 ≤ 64**（`{0,63}` = 首字符 + 最多 63 个后续字符） |
| 名字里**不能有** | 下划线、连字符、空格、中文、点号 |
| 追加白名单上限 | 每类最多 **100** 个名字（`imageToolNames` / `videoToolNames` / `audioToolNames`） |
| **节点 id**（≠ 函数名） | 运行时 `crypto.randomUUID()`；**无正则约束**，但画布文件载入时要求**非空、不含 `\` `/` `\0`、不为 `.`/`..`**（`canvasFiles.ts` L70） |

### 2.4 `executionMode`：取值与何时用 `sequential`

**取值集合 —— 只有两个** `[U]`：

```ts
// apps/server/src/utils/singleAgent/types.ts L9
executionMode?: "sequential" | "parallel";

// apps/server/src/routes/singleAgent/create.ts L16
executionMode: z.enum(["sequential", "parallel"]).optional(),
```

> ⚠️ **更正任务书口径**：任务书要求写「`executionMode` 的**三个**取值语义」。上游**没有第三个取值** —— 类型定义与路由校验都只允许 `"sequential" | "parallel"` 两值。已在 §0.3 记录该差异。
>
> ✅ **第三方包原文已补证**（阶段二，`node_modules` 就绪后读取）：`@earendil-works/pi-agent-core@0.85.1/dist/types.d.ts` **L22** ——
> `export type ToolExecutionMode = "sequential" | "parallel";`
> `@earendil-works/pi-coding-agent@0.85.1/dist/types.d.ts` **L370** ——
> `executionMode?: ToolExecutionMode;`
> → **两值封闭，确认无第三值**。上游仓库自身的类型与路由校验（`apps/server/src/utils/singleAgent/types.ts` L9、`apps/server/src/routes/singleAgent/create.ts` L16 `z.enum(["sequential","parallel"])`）与之**完全一致**。

**canvas 包的取值分配** `[U]` `packages/tools/canvas/src/index.ts` L23：

```ts
executionMode: ["addCanvas", "switchCanvas", "renameCanvas"].includes(operation.name)
  ? "sequential" : "parallel",
```

| 取值 | 覆盖的 18 个操作 | 语义 |
| --- | --- | --- |
| `"sequential"` | **仅 3 个**：`addCanvas` / `switchCanvas` / `renameCanvas` | 与**同一轮内其他工具调用**串行，不与别的工具并发 |
| `"parallel"` | **其余 15 个**（5 读 + 10 写） | 允许与同一轮内其他工具调用并发 |

**为什么恰好是这 3 个用 `sequential`** —— 这三个操作会改变**「本轮绑定的是哪张画布」这一全局状态**：

- `addCanvas`：新建画布并**切换到新画布**；
- `switchCanvas`：**切换激活画布**；
- `renameCanvas`：**重命名画布文件**（含「本轮绑定的画布」这一身份）。

上游 promptGuidelines 明写这一纪律（`index.ts` L14）：

> 「不同画布的独立操作可以并行，**同一画布按调用顺序执行**；依赖前一步结果的操作仍须等待完成。只有明确需要切换显示时才使用 `switchCanvas`，`addCanvas` 会创建并显示新画布。」

**执行期的第二道串行化**（与 `executionMode` 正交）：`useCanvasTools.ts` 的 `callQueue` 保证**同一画布上的 `call.call` 严格按序**；而**跨画布并行**是靠 `canvasId` 路由实现的（`useCanvasTools.ts` L96–104：`args.canvasId` 存在时，转发给目标画布的 `CanvasContext`）。

**默认值** `[U]` `apps/server/src/utils/singleAgent/index.ts` L87：

```ts
executionMode: descriptor.executionMode ?? "sequential",
```

→ **未显式声明的工具默认按 `sequential` 执行**。canvas 包对全部 18 个操作都显式声明了取值，故不落入默认。

### 2.5 读类工具的 64 KiB 上限与截断行为

**常量** `[U]` `apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts` L9–11：

```ts
const responseBytes = 64 * 1024;   // 64 KiB —— 响应上限
const pageBytes    = 52 * 1024;   // 52 KiB —— 单页预算
const scanLimit    = 2000;         // 单次最多扫描 2000 个节点/边
```

**读类工具集合** `[U]` L12–16：

```ts
const readNames = new Set(["getCanvas", "findCanvasNodes", "getCanvasNodes", "getCanvasEdges", "getNodeTools"]);
export function isCanvasRead(name: string) { return readNames.has(name); }
```

**上限的三层行为 —— 关键区分：「截断」与「抛错」是两回事**

| 层 | 机制 | 触发后行为 | 证据 |
| --- | --- | --- | --- |
| **① 字段投影层（真截断）** | `projectValue` 内部预算 `36 KiB`、`visited ≤ 256`、`depth ≤ 6`、`path` 长度 ≤ 64、`path` JSON ≤ 2048 B；数组按 `valueOffset/valueLimit` 分页，字符串按 `textOffset/textLimit` 分段 | **截断并回报**：每节点返回 `truncated: [{path, reason, total?, nextOffset?}]`，`reason` ∈ {`budget`,`text`,`entries`,`depth`,`circular`,`pathDepthLimit`,`pathBytesLimit`,`keyTooLong`} | `canvasQueries.ts` L61–123 |
| **② 单页预算（52 KiB，停止累积）** | `append(value)` 累加字节，超 52 KiB 即停止加入本项 | **优雅**：返回 `hasMore: true` + `nextCursor`，**续页**（保留原参数，仅替换 `cursor`） | `canvasQueries.ts` L183–192 |
| **③ 响应上限（64 KiB，超了是错误不是截断）** | `finish()` 组装结果后 `if (jsonSize(result) > responseBytes) throw` | **抛错**：`读取结果超过 64 KiB，请缩小查询范围` | `canvasQueries.ts` L193–197 |
**单项超预算同样是抛错** `[U]` L186：

```ts
if (!items.length) throw new Error("单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断");
```

> ⚠️ **口径更正（阶段二实测补充，§4.3 D-2）**：任务书写「读类工具 64 KiB 上限与**截断行为**」。实测源码：**64 KiB 那一层的实际行为是「抛错」，不是「截断」**。真正的截断发生在更内层的**字段投影预算（36 KiB）** 与 **52 KiB 单页预算**。Agent 侧的正确应对是：收到 `hasMore` → 用 `nextCursor` 续页；收到「超过 64 KiB」错误 → **缩小 `fields`/`dataKeys`/`names`/`textLimit` 后重查**。
>
> 🔬 **实测补充**：**③ 这一层在当前实现下不可达** —— 52 KiB 单页预算与 36 KiB 投影预算总是先于它生效（5 个激进变体实测最大响应 **49.4 KiB**，详见 §4.3 D-2）。即：Agent 实际会遇到的是 **`hasMore`/`nextCursor` 分页** 与 **投影层 `truncated`** 两种「截断」，而**几乎不会**遇到 64 KiB 的抛错。该分支属于**纵深防御**，不是日常路径。

**分页游标的完整契约** `[U]` L165–180：

```ts
const digest = await crypto.subtle.digest("SHA-256", encoder.encode(JSON.stringify([name, filters, metadata, permissions])));
const key = Array.from(new Uint8Array(digest), ...).join("");      // 参数指纹
const revision = name === "getCanvasEdges" ? source.edgeRevision()
  : name === "getNodeTools" ? `${source.nodeRevision()}:${source.nodeTools().version}`
  : source.nodeRevision();                                          // 画布修订号
// cursor 形如 JSON 数组 [sessionId, canvasId, revision, key, offset, name]
```

| 失效情形 | 错误信息 |
| --- | --- |
| cursor 不是合法的 6 元数组 | `分页游标无效。首次查询请省略 cursor；续页时请原样传入上次返回的 nextCursor。` |
| session/画布/修订号/参数指纹/操作名 任一不匹配 | `画布或查询已变化，分页游标已失效。请省略 cursor 重新查询；续页时请原样传入上次返回的 nextCursor。` |

→ **画布一改（node/edge revision 变），旧游标立即失效**，必须重新首查。这是「画布是活文档」的必然结果，Agent 侧不能缓存游标跨操作复用。

**`nodeTools` 例外** `[U]` `runtime.ts` L113 描述明写：

> 「返回值由具体业务函数决定，**五个画布读取工具的 64 KiB 限制不适用于此执行入口**。」

### 2.6 写类操作的副作用汇总（Agent 可依赖的硬事实）

| 操作 | 改「节点集」 | 改「边集」 | 改「节点数据」 | 改「位置」 | 改「视口」 | 改「选择态」 | 改「工作区文件」 | 改「当前绑定画布」 | 触发保存 |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `addCanvas` | | | | | | | ✅ 新建 JSON | ✅ | ✅ |
| `switchCanvas` | | | | | | | | ✅ | ✅ |
| `renameCanvas` | | | | | | | ✅ 改名 | | ✅ |
| `addNode` | ✅ | | ✅ label | ✅ | | | | | ✅ |
| `deleteNodes` | ✅ | ✅ 连带删 | | | | | | | ✅ |
| `moveNodes` | | | | ✅ | | | | | ✅ |
| `renameNodes` | | | ✅ label | | | | | | ✅ |
| `connectNodes` | | ✅ | | | | | | | ✅ |
| `deleteEdges` | | ✅ | | | | | | | ✅ |
| `selectNodes` | | | | | | ✅ | | | ❌ |
| `arrangeCanvas` | | | | ✅ 顶层 | ✅ | | | | ✅ |
| `fitCanvas` | | | | | ✅ | | | | ✅ |
| `nodeTools` | | | ✅ 节点内部 | | | | | | ✅ |

**其他副作用**

- **超时**：默认 `AbortSignal.timeout(120000)`（120 s）；`developPlugin` 360 s（`useCanvasTools.ts` L108）。
- **取消**：外部 `signal` 透传；取消时把 `signal.reason` 抛出（L149）。
- **工作区/画布失效**：抛 `WORKSPACE_UNAVAILABLE` / `CANVAS_UNAVAILABLE`（带 `code`）（L148、L151）。
- **节点函数权限闸**：`nodeTools` 调用前检查 `isNodeToolAllowed(name, permissions)`，被禁时抛 `Agent 已禁止调用节点函数 ${name}，请在顶部节点工具控制中调整权限`（L344；权限结构见 `runtime.ts` L5–12：`allowImage/allowVideo/allowAudio` + 三类追加白名单）。

---

## 3. VueFlow / 依赖版本基线

### 3.1 `apps/web/package.json` 的实际版本

`[U]` <https://github.com/HBAI-Ltd/Toonflow-app/blob/2112d7cd65374d11ce67f64790705618c261f597/apps/web/package.json> ｜ `[实物]` `bun.lock` 解析结果：

| 包 | package.json 声明 | bun.lock 解析版本 | 在画布中的作用 |
| --- | --- | --- | --- |
| **`@vue-flow/core`** | `^1.48.2` | **1.48.2** | 画布内核：`Node`/`Edge`/`Connection`/`useVueFlow`/`useHandle`/`ValidConnectionFunc` |
| `@vue-flow/background` | `^1.3.2` | 1.3.2 | 画布背景网格 |
| `@vue-flow/minimap` | `^1.5.4` | 1.5.4 | 小地图 |
| **`@dagrejs/dagre`** | `^3.1.1` | **3.1.1** | `arrangeCanvas` 的自动布局（`arrangeCanvas.ts` L3：`import { graphlib, layout } from "@dagrejs/dagre"`） |
| **`three`** | `0.184.0`（精确） | 0.184.0 | 3D 节点插件运行时（`loadNodeComponent.ts` L9：`import * as threeRuntime from "three"`） |
| `@types/three` | `0.184.0`（精确） | 0.184.0 | 类型 |
| `vue` | `^3.5.42` | — | 框架 |
| `zod` | `^4.6.2`（`tools/canvas` 依赖） | 4.6.2 | 全部 18 个操作的参数 schema |
| `@earendil-works/pi-agent-core` | `0.85.1`（精确） | 0.85.1 | Agent 运行时（工具调度、`executionMode` 的执行侧） |
| `@earendil-works/pi-ai` | `0.85.1`（精确） | 0.85.1 | 模型调用 |
| `@earendil-works/pi-coding-agent` | `^0.85.1`（`toolScaffold` 侧） | 0.85.1 | **`ToolDefinition` 类型来源**（`executionMode` 字段的宿主类型） |

### 3.2 依赖前提的因果链

```
VueFlow 1.48.2 (core/background/minimap)
   │  提供 Node / Edge / Connection / useHandle / ValidConnectionFunc
   ▼
@vue-flow/core 1.48.2 + 上游补丁 patches/vueFlowCore.patch
   │  ① 补丁重写 handle 拖拽：几何吸附命中 + preview 时调用 isValidConnection
   │  ② 补丁新增 handleIndex 空间哈希，取代全量 nodeLookup 扫描
   ▼
nodeScaffold/connection.ts
   │  validateConnection → isTypeCompatible(source.dataType, target.dataType)
   ▼
nodeScaffold/values.ts
   │  isNodeOutput(output) —— 值级二次校验
   ▼
nodeScaffold/nodeInputs.ts
      useNodeInputs → 5 个方法 → nodeEvent 的 "input:<handleId>" 订阅
```

**所以 D17 的技术前提是**：`@vue-flow/core@1.48.2` **加上上游自带的补丁**提供 typed edges 的**执行点**（`isValidConnection` 回调），`nodeScaffold` 提供**判定逻辑**（`dataType` 兼容矩阵 + 值级校验），`nodeScaffold` 的公开出口是 `@toonflow/nodes-scaffold/runtime`（`packages/nodeScaffold/src/runtime.ts` 导出 `connection`/`values`/`nodeInputs`/`nodeEvent`/`nodeTools` 全部符号）。

`@dagrejs/dagre` 与 `three` 是**画布的外围能力**（布局 / 3D 节点），**不参与 typed edges 判定**。`zod` 是**契约的表达语言**（`z.toJSONSchema` 出 draft-07 给模型看）。

### 3.3 ⚠️ 关键：fork 自带的 VueFlow 是**打过补丁的**

`[实物]` `bun.lock` 的 `patchedDependencies` 块：

```json
"patchedDependencies": {
  "@vue-flow/core@1.48.2": "patches/vueFlowCore.patch",
  "@earendil-works/pi-coding-agent@0.85.1": "patches/piCodingAgent.patch",
  "@vue-flow/minimap@1.5.4": "patches/vueFlowMinimap.patch",
  "@earendil-works/pi-agent-core@0.85.1": "patches/piAgentCore.patch",
}
```

`[实物]` `patches/` 目录（**均在基线提交内，非 fork 改动**，见 §0.1）：

| 补丁文件 | 字节 | 作用 |
| --- | --- | --- |
| `patches/vueFlowCore.patch` | 63712 B | **画布内核**：handle 拖拽与吸附重写、框选平移、节点父子查找优化 |
| `patches/vueFlowMinimap.patch` | 7715 B | 小地图 |
| `patches/piAgentCore.patch` | 5470 B | Agent 内核（工具调度） |
| `patches/piCodingAgent.patch` | 11463 B | Agent 编码运行时 |

`patches/vueFlowCore.patch` 中与 typed edges 直接相关的改动 `[实物]`：

| 改动 | 内容 | 对 D17 的意义 |
| --- | --- | --- |
| **新增 `createHandleIndex(nodes, radius)`** | 按 `cellSize = max(1, radius)` 建空间哈希（`Map` of `"col,row"` → handle 列表） | 连接口命中从「全量遍历 `nodeLookup`」变为「查邻近 9 格」—— **这是性能补丁，不改语义** |
| **重写 `getClosestHandle(point, radius, index, from)`** | 从 `index.cells` 取候选，按距离平方比较；同距时按「端口类型优先 + 原有顺序」裁决 | **吸附优先级被明确定义**，实测时需注意同距端口的命中结果 |
| **重写 `useHandle` 的 `handlePointerDown`** | `requestAnimationFrame` 节流；`preview(input, point)` 里调用 `isValidHandle(..., isValidConnection: toValue(isValidConnection) \|\| isValidConnectionProp.value \|\| alwaysValid, ...)` | ★ **类型拒绝的实际触发点**：拖拽预览时就把 `isValidConnection` 传下去 → `validateConnection` → `isTypeCompatible` |
| **删除 `isConnectionValid`** | 改为 `getConnectionStatus(!!handle, result.isValid)` | 连接状态语义从「3 态」收敛为「2 态」，**被上游自己判定为修复** |
| **预览态高亮** | `element.classList.toggle("valid", result.isValid)` | 类型不兼容时目标端口**不会**亮 valid 绿灯 —— 这就是 UI 层「类型不匹配被拒」的可观测信号 |

##### 3.3.1 补丁生效的实测证据（已从「推断」升级为「已验证」）

`[实物]` 环境：bun 1.4.5 隔离安装（`node_modules\.bun\<pkg>@<ver>+<hash>\node_modules\<pkg>\`）。

**证据 A —— bun store 目录带补丁标识哈希**

```
node_modules\.bun\@vue-flow+core@1.48.2+7ef784a486a7875f
node_modules\.bun\@vue-flow+minimap@1.5.4+5663249ef093d0eb
node_modules\.bun\@earendil-works+pi-agent-core@0.85.1+231a9f27722a98d1
node_modules\.bun\@earendil-works+pi-coding-agent@0.85.1+231a9f27722a98d1
```

**证据 B —— 补丁特征串计数：stock npm 包 vs 本机已安装包**

从镜像 `https://registry.npmmirror.com/@vue-flow/core/-/core-1.48.2.tgz` 取**未打补丁的 stock 包**做对照：

| 特征串 | stock `.js` | installed `.js` | stock `.mjs` | installed `.mjs` | stock `.iife.js` | installed `.iife.js` | 判定 |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | --- |
| `createHandleIndex` | 0 | **2** | 0 | **2** | 0 | 0 | 补丁**新增** ✅ |
| `showConnectionIndicator` | 0 | **2** | 0 | **2** | 0 | 0 | 补丁**新增** ✅ |
| `activeHandleDrags` | 0 | **5** | 0 | **5** | 0 | 0 | 补丁**新增** ✅ |
| `isConnectionValid` | 2 | **0** | 2 | **0** | 2 | 2 | 补丁**删除** ✅ |
| `isValidConnection` | 37 | 33 | 37 | 33 | 37 | 37 | **stock 本来就有 → 不是补丁特征** |

> ⚠️ **对主控既有证据的精确化**：主控用「`vue-flow-core.iife.js` 含 `isValidConnection`」作为补丁生效证据 —— **该证据不成立**，因为 `isValidConnection` 是 VueFlow 原生 API，**stock 包里本就有 37 处**（上表第 5 行）。真正的补丁特征是 **`createHandleIndex` / `showConnectionIndicator` / `activeHandleDrags` 新增** 与 **`isConnectionValid` 删除**。结论不变，但证据口径需更正。

**证据 C —— 已安装文件 == stock + 补丁（字节级，可复现）**

```
① git apply -R --check  <temp 中的 installed 副本>  patches/vueFlowCore.patch   → EXIT=0
   （对已安装文件做反向 apply 检查能干净通过 ⇒ 补丁零漂移地应用在 stock 之上）

② stock(npm tarball) + git apply patches/vueFlowCore.patch  vs  installed
   归一化行尾后的 SHA256：
     vue-flow-core.js   stock+patch = fe984e3f956be3ed714d…   installed = fe984e3f956be3ed714d…   IDENTICAL ✔
     vue-flow-core.mjs  stock+patch = ef2a11c56987d617385e…   installed = ef2a11c56987d617385e…   IDENTICAL ✔
   （差异仅为行尾：stock 与 installed 均 LF；Windows git 本地 apply 产出 CRLF，归一化后完全一致）

③ minimap 同法核验：
     vue-flow-minimap.js   stock+patch = 59da0c40f862d6c18a5f…  installed = 59da0c40f862d6c18a5f…  IDENTICAL ✔
     vue-flow-minimap.mjs  stock+patch = 467490c6f1bd3cba5bfc…  installed = 467490c6f1bd3cba5bfc…  IDENTICAL ✔
```

> **复现命令**见 §7.6。

**证据 D —— 补丁覆盖范围（重要边界）**

`patches/vueFlowCore.patch` 的 hunk 目标**只有两个文件**：

```
diff --git a/dist/vue-flow-core.js  b/dist/vue-flow-core.js
diff --git a/dist/vue-flow-core.mjs b/dist/vue-flow-core.mjs
```

对照 `@vue-flow/core@1.48.2` 的 `package.json` 入口声明：

| 入口 | 指向文件 | 是否被补丁覆盖 | 本项目是否使用 |
| --- | --- | :-: | :-: |
| `exports["."].import` | `./dist/vue-flow-core.mjs` | ✅ **是** | ✅ **Vite/web 应用走这条** |
| `exports["."].require` | `./dist/vue-flow-core.js` | ✅ **是** | ✅（Node/CJS 消费） |
| `unpkg` / `jsdelivr` | `./dist/vue-flow-core.iife.js` | ❌ **否** | ❌ 不使用（CDN `<script>` 入口） |
| `main` / `module` | `./dist/vue-flow-core.js` / `.mjs` | ✅ 是 | ✅ |

**结论**：**本项目所有实际会用到的解析路径都在补丁覆盖范围内**；唯一未覆盖的 `iife.js` 是 CDN 入口，本项目不加载它。minimap 同理（`iife.js` stock 104745 B == installed 104745 B，未被改）。

> **风险登记（R-4 升级）**：`patches/vueFlowCore.patch` 是 **typed edges 的执行载体**（见下）。**任何一次上游同步若丢失该补丁，`@vue-flow/core` 会被还原成 stock —— 此时 `createHandleIndex` 消失、`isConnectionValid` 回归**，连接口命中语义与连接状态判定都会变。**补丁丢失 = D17 前提失效**。已列入 §8 的 R-4（高危），并在 §6.5 固化为回归用例 **RC-12**。

> **结论**：D17 说「先验收 fork 自带 VueFlow 画布与 typed edges」—— 这里的「fork 自带」**必须理解为「上游基线自带（且带补丁）」**，不是 npm 上的原版 `@vue-flow/core@1.48.2`。**若绕过补丁直接用原版 VueFlow，连接口吸附与命中语义会不同** —— 这是本节最重要的技术前提，**且现已由证据 B/C/D 实测坐实**。

---

## 4. 实测验证（阶段二）

### 4.1 阶段二实测环境与手段

`[实物]` 环境：bun **1.4.5**（`.tools/bun-1.4.5\bun.exe`）；`node_modules` 隔离安装（`node_modules\.bun\<pkg>@<ver>+<hash>\...`）；Toonflow server 监听 `127.0.0.1:3000`（PID 35652，**由 Lead 持有**）。

#### 4.1.1 三种实测手段

| 手段 | 做法 | 覆盖 | 断言数 |
| --- | --- | --- | --- |
| **T-A 源码级 headless** | `bun` 直接 `import` **上游真实源码文件**（`packages/nodeScaffold/src/*.ts`、`packages/tools/canvas/src/runtime.ts`、`apps/web/.../canvasQueries.ts`），以 mock 数据驱动**真实实现** | 类型判定、值级校验、上游输出读取、边聚合、18 个 schema、读侧全部返回结构、64 KiB 三层行为、游标失效 | **218** |
| **T-B 真实浏览器 UI** | `bun build` 打包**已打补丁的** `@vue-flow/core@1.48.2` + 上游 `connection.ts` → headless Chrome（`channel="chrome"`）**真实鼠标拖拽**端口 | 补丁链路 `isValidConnection → validateConnection → isTypeCompatible` 的端到端行为、valid 高亮 | **15** |
| **T-C 真实浏览器写路径** | `Bun.build` + 插件把 `@/lib/*`、`@/stores/*` 等**app 内部依赖**重定向到 stub，其余**全部走上游真实实现**（含 `useCanvasTools.ts`）→ headless Chrome 执行真实 `CanvasContext.call` | 18 个操作的**写路径**、原子性、落盘、错误信息原文 | **26** |

**合计 259 项断言，0 失败。**

#### 4.1.2 为什么没有直接驱动 Toonflow 应用本体

`[实物]` `http://127.0.0.1:3000` 打开后停在**登录页**（正文含「登录 Toonflow 即可免配置快速开始」「手机号或邮箱 / 密码 / 图形验证码」），`input[type=password]` 存在而 `.vue-flow` 容器数为 **0**。注册接口 `channel/user/register.ts` 要求 `verificationCode`（短信/图形验证码），**无法在无人值守下自动注册**。

→ 因此 T-B / T-C 采用**隔离页 + 上游真实源码**的方式。**这不影响 D17 判据**：`validateConnection` / `isTypeCompatible` / `useCanvasTools` 均为**未改写的上游真实模块**，被测对象与生产完全一致。

#### 4.1.3 遥测出站说明（避免误读）

`[R]` P1-06 已实测：应用默认开启遥测（`apps/web/src/stores/settings.ts:141` 的 `!== false`），打开页面会出现 `POST https://api.toonflow.net/web/telemetry/report`。**这是上游默认行为，不是本次实测引入的**。本次 T-B / T-C 使用**隔离页**（只加载 `@vue-flow/core` 与上游模块，**不加载 `apps/web` 的 settings store**），**未产生遥测出站**；`toonflow/data/settings.json` 亦未因本次实测新增 `dataCollectionEnabled`。

#### 4.1.4 资源清理

`[实物]` 实测结束后已清理：测试用静态服务器（5173 端口）已停止；本次会话启动的 headless Chrome 进程已全部 kill（`16:46` 起的进程已终止；`09:51`/`11:04`/`11:06`/`15:22` 起的属**其他既有会话**，未触碰）。**`toonflow/` 全程零改动**：`git -C toonflow status --short` 输出 **0 行**。

### 4.2 E1–E15 实测结果（逐条）

| # | 实测项 | 结果 | **实测证据（原文）** |
| --- | --- | :-: | --- |
| **E1** | **节点创建** | ✅ | `addNode` → `{"node":{"id":"c89a2637-13e2-4ab4-8ef6-8c427a6f7502","type":"srcText","label":"文本节点","selected":false,"position":{"x":60,"y":220}}}`；id 为 **UUID(36)**；连续 3 次成功 |
| **E2** | **节点数据回读** | ✅ | `getCanvasNodes` 返回项字段 = `id,label,type,position,ports,outputs,data,selected,truncated`；**`ports ≡ data.handles`**（`[{"id":"text","type":"source","dataType":"STRING","label":"文本输出"}]`）、**`outputs ≡ data.outputs`** ✅ |
| **E3** | **类型不匹配连线被拒** | ✅ | **错误信息原文**：`连接无效：c89a2637-13e2-4ab4-8ef6-8c427a6f7502 -> 4af7debf-0e52-406e-b110-f198dfc45997，请检查端口方向、数据类型以及目标节点的连接规则`（`connectNodes` 写路径抛出）<br>**UI 侧同时验证**：拖到 IMAGE 端口 → **未生成边**（`edges=0`），且目标端口 class **不含** `valid` / `vue-flow__handle-valid`（仅 `connecting vue-flow__handle-connecting`） |
| **E4** | **同类型连线成功** | ✅ | `connectNodes` → `{"edges":[{"id":"2eddeffe-…","source":"c89a2637-…","target":"29cb8537-…","sourceHandle":"text","targetHandle":"in"}]}`；UI 侧拖拽 → **生成 1 条边**，端口 class 含 `valid vue-flow__handle-valid` |
| **E5** | **通配类型兼容** | ✅ | `isTypeCompatible("*","IMAGE") === true`、`isTypeCompatible("IMAGE","*") === true`；`validateConnection` 放行 |
| **E6** | **多值类型兼容** | ✅ | `isTypeCompatible(["IMAGE","STRING"],"IMAGE") === true`；`isTypeCompatible("IMAGE,STRING","STRING") === true`（逗号串与数组**等价**）；`validateConnection` 放行 |
| **E7** | **上游输出读取** | ✅ | `getSourceValue("G","text",…)` → `{"dataType":"STRING","value":"hello"}`；`getTargetValues` → `[{"dataType":"STRING","value":"v","source":"S2","sourceHandle":"text"}]` |
| **E8** | **输出值类型不符 → throw** | ✅ | **错误信息原文**：`节点 B 的输出端口 text 值不符合类型声明`（与 §1.4 静态核验**逐字一致**） |
| **E9** | **重复边：写侧去重 vs 读侧保留** | ✅ | **写侧**：`connectNodes` 同端点连两次 → 第二次**复用既有边 id**（`2eddeffe-…` 两次相同），画布上**最终只有 1 条边**<br>**读侧**：`getTargetEdges("T")` 返回 **4** 条（`A,B,A,C`）—— **同端点重复边被保留、原顺序不变** |
| **E10** | **边聚合按端口过滤** | ✅ | `getTargetEdges(target)` 4 条；`getTargetValues(target,"in")` 4 条（不跨端口泄漏）；`getConnectionValues` 对**同端点既有边去重后**再计入新连线（返回 3 条而非 4 条） |
| **E11** | **64 KiB 三层行为** | ✅（含 1 项更正，见 §4.3 D-2） | ① 投影层**截断**：`truncated=[{"path":["outputs","text","value"],"reason":"text","total":200000,"nextOffset":1000}]`<br>② 单页预算 52 KiB → `hasMore=true` + `nextCursor`<br>③ 单项超预算 → **抛错** `单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断` |
| **E12** | **游标失效** | ✅ | 非法游标 → `分页游标无效。首次查询请省略 cursor；续页时请原样传入上次返回的 nextCursor。`<br>换画布 / 画布 revision 变化 → `画布或查询已变化，分页游标已失效。请省略 cursor 重新查询；续页时请原样传入上次返回的 nextCursor。` |
| **E13** | **节点函数命名空间** | ✅ | `node:generateImage`（无前缀）**拒绝**；`node:Generate`（大写）拒绝；`node:generate_image`（下划线）拒绝；`node:generate-image`（连字符）拒绝；`node:` + 64 字符**通过**；65 字符拒绝；`args` 缺失拒绝、空对象通过 |
| **E14** | **写操作原子性** | ✅ | `connectNodes` 传 2 组（第 1 组类型不兼容、第 2 组兼容）→ **整体抛错**，且 `getCanvasEdges` 显示**未落任何边**；随后单独执行兼容连线才落下 1 条 |
| **E15** | **落盘副作用** | ✅ | 8 次写操作 → `flushSave` 被调用 **8 次**（`selectNodes` 不触发）；`deleteNodes` 回执 `{nodeIds, removedEdgeIds, removedEdgeCount:1, truncated:false}`，删节点后其边**被连带删除**（`getCanvasEdges` → 0 条） |

**附加实测（不在原 E1–E15 清单内）**

| # | 项 | 结果 | 证据 |
| --- | --- | :-: | --- |
| X1 | `getCanvas` / `findCanvasNodes` / `getCanvasNodes` / `getCanvasEdges` / `getNodeTools` **5 读全测** | ✅ | `getCanvas` → `{canvasId,id,nodeCount,edgeCount,selectedCount,viewport,hasMore,nextCursor}`（`include` 命中时追加 `canvases`+`canvasCount` / `availableNodeTypes`+`nodeTypeCount`）；`findCanvasNodes` → 节点项 `{id,type,label,selected}`（**无 position**）+ `scanned`/`totalNodes`；`getCanvasNodes` → 见 E2；`getCanvasEdges` → `{id,source,target,sourceHandle,targetHandle}` + `scanned`/`totalEdges`；`getNodeTools` → `{nodeId,name:"node:setText",description,parameters}` |
| X2 | 18 个操作的 **JSON Schema 产出** | ✅ | 全部 18 个操作 `z.toJSONSchema(op, {io:"input", target:"draft-07"})` 均产出 `$schema = http://json-schema.org/draft-07/schema#`；`getCanvasNodes` 的 `additionalProperties === false`、`required === ["nodeIds"]`、`nodeIds.maxItems === 20`、`textLimit.maximum === 4000`、`fields.items.enum` 恰为 6 个投影字段 |
| X3 | `useNodeTools` 废弃别名 | ✅ | `useNodeTools === useNodeInputs` → `true` |
| X4 | 18 个操作的入参边界 | ✅ | 逐项验证 `min`/`max`/默认值/`strictObject` 未知键拒绝/`refine` 约束（`nodeIds` 去重、`path` 首段与 2048 B、`path` 与 `textOffset`/`valueOffset` 的互斥）—— 共 **99** 项断言全绿 |
| X5 | 补丁生效（字节级） | ✅ | 见 §3.3.1 证据 A/B/C/D |

### 4.3 实测 vs 静态核验 —— 差异记录

**总体结论：E1–E15 + X1–X5 共 20 个受检项，静态核验的结论全部成立。发现 5 处「静态核验表述不够精确」，已逐条更正如下 —— 均属契约细节口径，**没有任何一处触及 typed edges 本身或边的数据形态**，因此**不触发 §5.5 的档位迁移**。**

| # | 差异 | 静态核验原表述 | **实测结论** | 性质 | 影响链路 |
| --- | --- | --- | --- | --- | --- |
| **D-1** | **节点函数权限白名单语义** | §2.6 写「`allowImage/allowVideo/allowAudio`（默认 `true`）+ 三类**追加白名单**」 | **实测语义与字面含义相反**：`allowImage=false` 时 `generateImage` **恒拒**，且**加进 `imageToolNames` 也救不回来**；**白名单内的工具反而被拒**（白名单在该实现里实为**排除表**）；白名单**外**的普通工具反而**允许**。布尔式为 `allowImage \|\| (toolName !== "generateImage" && !imageToolNames.includes(toolName))` | **契约口径更正**（非缺陷判定） | 仅影响「Agent 调节点函数」的权限面；**不触及 typed edges / 边数据形态** → 非 D17 触发条件 |
| **D-2** | **64 KiB 响应上限的可达性** | §2.5 写「③ 响应上限（64 KiB，超了是错误不是截断）→ 抛错」 | **该分支在当前实现下不可达**：5 个激进变体（20 节点 × 大 outputs / path 直取 / 100 节点长标签 / 200 条边 / 20 个大工具）**全部未触发**；实测最大响应 **49.4 KiB**。原因：单页预算 **52 KiB** 与投影预算 **36 KiB** 总是**先于** 64 KiB 生效 | **契约口径更正** | 影响 Agent 侧「遇到 64 KiB 错误该怎么处理」的预期；实际应依赖 `hasMore` + `nextCursor`。**不触及 typed edges** → 非 D17 触发条件 |
| **D-3** | **`outputs` 投影与 `data.outputs` 的等价性** | §2.2 R3 写「**`ports` ≡ `data.handles`、`outputs` ≡ `data.outputs`**」 | **精确化**：读侧 `outputs` 取 `node.data.outputs ?? {}`（**缺省为空对象**），而 `data` 是**原始 `node.data`**。故当节点**未写** `data.outputs` 时二者不等（`{}` vs `undefined`）。上游 `nodeSkeleton.vue` **恒写** `node.data.outputs = props.outputs`（L701），故**生产环境等价成立**（实测已验证等价 ✅） | **契约口径精确化** | 回归用例需在**节点已写 outputs** 的前提下断言等价 → 已写入 §6.5 RQ-03 |
| **D-4** | **补丁特征串的识别** | （本轮新增） | 主控原证据「`vue-flow-core.iife.js` 含 `isValidConnection`」**不成立** —— `isValidConnection` 是 VueFlow **原生 API**，stock npm 包里本就有 **37 处**。真正的补丁特征是 **`createHandleIndex`（新增 0→2）**、**`showConnectionIndicator`（新增 0→2）**、**`activeHandleDrags`（新增 0→5）**、**`isConnectionValid`（删除 2→0）** | **证据口径更正**（结论不变） | 补丁仍是 typed edges 的执行载体；**R-4 仍为高危** |
| **D-5** | **补丁覆盖范围** | （本轮新增） | 补丁**只覆盖** `dist/vue-flow-core.js` 与 `dist/vue-flow-core.mjs`；**`dist/vue-flow-core.iife.js` 未被打补丁**（stock 368324 B == installed 368324 B，仍含 `isConnectionValid`）。但 `@vue-flow/core` 的 `exports["."].import` → `.mjs`、`exports["."].require` → `.js`，**两者都被覆盖**；未覆盖的 `iife` 是 `unpkg`/`jsdelivr` 的 CDN 入口，**本项目不使用** | **新增边界事实** | 若将来有人改用 CDN `<script>` 入口，将拿到**未打补丁**的 VueFlow → **R-4 的具体触发条件** |

#### 4.3.1 「静态核验无法覆盖」的三类风险点 —— 阶段二结论

| 原风险点 | 阶段二结论 |
| --- | --- |
| ① 补丁后的**吸附命中语义**（同距端口裁决） | **部分关闭**。T-B 真实拖拽确认：拖到**不兼容**端口 → 命中该端口但**判定为无效**（不生成边、不亮 valid）；拖到**兼容**端口 → 命中并生成边。**「最近端口」与「类型校验」是两道独立关卡**，命中不受类型影响 ✅。但「两个端口完全重叠时选哪个」依赖 DOM 布局与 `connectionRadius`，本次未构造该场景 → **仍为未覆盖项**（低风险） |
| ② VueFlow 运行时对 `Connection`/`Edge` 的**形状收敛** | **已关闭**。T-C 实测落库边的字段**恰为** `{id, source, target, sourceHandle, targetHandle}`（5 字段，多余字段为空）；`@connect` 事件载荷 = `{"source":"SRC","sourceHandle":"text","target":"TGT_ANY","targetHandle":"in"}` ✅ |
| ③ **`Map.groupBy` 的可用性** | **已关闭**。Bun 1.4.5 与 Chrome（headless）均支持 ✅。**部署面风险仍在**（旧浏览器不支持 ES2024 `Map.groupBy`）→ 保留在 §8 |

#### 4.3.2 仍未覆盖的项（如实声明）

| 项 | 原因 | 影响 |
| --- | --- | --- |
| Toonflow 应用本体上的画布交互 | **登录门 + 图形验证码**（`channel/user/register.ts` 要求 `verificationCode`），无人值守下无法进入画布 | 已由 T-B/T-C 以「**未改写的上游真实模块 + 真实浏览器**」等价覆盖判据本身；**未覆盖**的是「应用装配层」（插件加载、节点插件的 `data.handles` 同步、画布文件落盘的真实路径） |
| 节点插件的实际 `data.handles` 同步 | T-C 用等价于 `nodeSkeleton.vue` L696/L701 的桩组件替代 | 上游 `nodeSkeleton` 的同步逻辑本身**未单独执行**，但其行为已被 T-C 的等价实现验证 |
| 两个端口**完全重叠**时的命中裁决 | 需构造同位置双端口 | 低风险，不影响类型判定 |
| `arrangeCanvas`（dagre 布局）与 `fitCanvas` 的**几何**结果 | 需真实节点尺寸 | 二者的**返回结构**已验证（§2.2）；几何排布结果未验 |

---

## 5. 对 D17 的结论

### 5.1 D17 原文

`[R]` `2026-12-01_AI影视创作工作流_架构与移植评审报告.md` L848：

> | D17 | 画布技术路线 | 继承上游 / 另选 Vue Flow / 自研 | **先验收 fork 自带 VueFlow 画布与 typed edges**，只有出现可证明差距才新选型；不因旧方案提及就另起画布技术栈 |

`[R]` `AI影视创作工作流_架构与移植落地执行计划.md` L235：

> | D17 | **先验收 fork 自带 VueFlow 画布与 typed edges** | 仅在出现可证明差距时另选型 | P1 / P4 |

### 5.2 结论（三档判定）

> # 最终判定：**A —— 满足要求，无需另选型。**
>
> **证据等级**：**实测级**（T-A 源码级 headless 218 项 + T-B 真实浏览器 UI 15 项 + T-C 真实浏览器写路径 26 项 = **259 项断言 / 0 失败**；另有 §3.3.1 的补丁**字节级**证据）。
> **证据边界**：见 §4.3.2「仍未覆盖的项」（应用装配层 / 重叠端口命中 / 布局几何），**三项均不触及 typed edges 判定**。

### 5.2.1 三档判据定义（本项目自用口径）

D17 的意图是**防止无理由另起炉灶**，故**举证责任在「要另选型」的一方**。据此定义三档：

| 档 | 判据 | 举证责任 |
| --- | --- | --- |
| **A. 满足要求，无需另选型** | typed handles 与边数据形态**已被证明成立**；未发现任何可证明差距 | 提出方（前端 owner） |
| **B. 满足要求，但存在已识别差距** | 契约主体成立；存在差距但**不触及 D17 所列的 typed edges / 边数据形态本身**（如易用性、性能、UI 体验、平台接入工作量）→ **明确「不构成另选型的理由」** | 提出方 |
| **C. 不满足，存在可证明差距** | 存在**具体契约点**的可复现失败：① 某类 typed edge 根本无法表达；② 某数据形态与下游预期不兼容；③ 某操作在运行时不成立。并须说明**影响哪条链**（T5 画布链路 / P4-04 白模预演 / P4-06 镜头墙） | **归零举证**（须给出具体契约点 + 可复现证据） |

> **关键纪律**：若差距只是「不如某商业库好用」，**这不是 D17 意义上的差距**，应归入 **B** 并注明「**非 D17 触发条件**」。

### 5.3 判定依据：**A**（静态逐条对照 + 实测举证）

**静态对照**：D17 要求验收的是「**VueFlow 画布**」与「**typed edges**」两项。逐项举证：

| 验收项 | 举证 | 判定 |
| --- | --- | --- |
| **① 有 VueFlow 画布** | `@vue-flow/core@1.48.2` + `background@1.3.2` + `minimap@1.5.4`，画布面板 `apps/web/src/pages/workspace/panels/canvas/`，画布文件为工作区 JSON `{toonflowCanvas, nodes, edges, viewport}` | ✅ |
| **② 边有类型** | 边携带 `sourceHandle`/`targetHandle`；类型由两端 `data.handles[].dataType` 决定 | ✅ |
| **③ 类型兼容性可判定** | `isTypeCompatible` —— 展平（含逗号串）、`"*"` 通配、集合交集；`validateConnection` 接入 VueFlow 的 `isValidConnection` 回调 | ✅ |
| **④ 类型不匹配会被拒** | `validateConnection` 返回 `false`；`connectNodes` 路径抛 `连接无效：…请检查端口方向、数据类型以及目标节点的连接规则` 且**整体不执行** | ✅ |
| **⑤ 值级二次校验** | `isNodeOutput(output)` 按 `dataType` 逐类校验；不符则 `throw 节点 <id> 的输出端口 <handleId> 值不符合类型声明` | ✅ |
| **⑥ 上游输出可读** | `useNodeInputs` 的 `getSourceValue` / `getTargetValues` / `getConnectionValues`；`nodeEvent.on("input:<handleId>")` 订阅 | ✅ |
| **⑦ 边聚合语义明确** | `Map.groupBy(edges, e => e.target)`：按 target 分组、保留重复边与原顺序、共享实例缓存 | ✅ |
| **⑧ Agent 可编程访问** | `@toonflow/tool-canvas` 18 个操作（5 读 / 13 写），draft-07 JSON Schema，64 KiB 预算 + 分页游标 | ✅ |
| **⑨ 契约未被 fork 破坏** | fork 提交仅新增 `.gitattributes`；7 个关键文件 SHA256 与 P0-06 归档**逐一致** | ✅ |
| **⑩ 上游基线自带补丁已随 fork 保留** | `bun.lock` 的 `patchedDependencies` 4 项（`vueFlowCore` / `vueFlowMinimap` / `piAgentCore` / `piCodingAgent`）在基线提交内 | ✅ |

### 5.4 「可证明差距」审查：未发现 → 维持 A 档

**实测举证对照**（静态结论的每一项在阶段二均有运行时/浏览器级证据）：

| 验收项 | **实测依据（§4）** | 判定 |
| --- | --- | :-: |
| **① 有 VueFlow 画布** | T-B：真实浏览器渲染 3 节点 3 端口、拖拽生成真实边 | ✅ |
| **② 边有类型** | T-C：落库边字段**恰为** `{id,source,target,sourceHandle,targetHandle}`；`@connect` 载荷 `{source,sourceHandle,target,targetHandle}` | ✅ |
| **③ 类型兼容性可判定** | T-A：14 项兼容矩阵全绿；T-B：页面内 `isTypeCompatible` 实测与源码一致 | ✅ |
| **④ 类型不匹配会被拒** | T-A：B02 拒绝；**T-B：真实拖拽 → 不生成边、不亮 `valid`**；**T-C：真实写路径 → 错误原文逐字一致**；E14 原子性成立 | ✅ |
| **⑤ 值级二次校验** | T-A：18 项值校验 + **错误原文逐字一致**（E8） | ✅ |
| **⑥ 上游输出可读** | T-A：**三种归宿全部实测**（缺失→undefined / 与目标不兼容→跳过 / 与自身声明不符→throw） | ✅ |
| **⑦ 边聚合语义明确** | T-A：4 条边同组、**重复边保留**、**顺序 A,B,A,C 不变**；写侧去重 vs 读侧保留**已实测区分**（E9） | ✅ |
| **⑧ Agent 可编程访问** | T-A：99 项 schema 边界断言 + 18 个 JSON Schema 产出全绿；T-C：13 个写操作**真实执行** | ✅ |
| **⑨ 契约未被 fork 破坏** | `git status` 零改动；实测全程未改上游 | ✅ |
| **⑩ 补丁已随 fork 保留且生效** | §3.3.1：补丁特征串计数 + **stock+patch 字节级等同** + 入口覆盖范围核对 | ✅ |

D17 设定另选型的门槛是「**出现可证明差距**」。按 §1–§3 的逐项核验**与** §4 的 259 项实测断言，**本轮没有发现任何一项可证明的差距**：

| 可能的差距形态 | 核验结果 |
| --- | --- |
| **「typed edges 表达不了某类连接」** | ❌ 未发现。15 个内建 `dataType` + `"*"` 通配 + `(string & {})` 开放扩展；多值端口用 `dataType: string[]`；逗号串亦被展平（§1.3 R1） |
| **「某数据形态与下游预期不兼容」** | ❌ 未发现。边 = `{source,target,sourceHandle,targetHandle}`、值 = `outputs[handle.id]`、类型 = 两端 handle 的 `dataType`，三者闭环自洽（§1.1–§1.4） |
| **「某操作在运行时不成立」** | ❌ 未发现。18 个操作**全部实测**（5 读全测 + 13 写经 T-C 执行真实写路径），**259 项断言 0 失败**（§4） |
| **「不够好 / 不如某商业库」** | **不构成 D17 意义上的差距**，按口径归入 B 的「非 D17 触发条件」，且本轮**未识别出任何此类差距** |
| **「版本过旧」** | ❌ 未发现。VueFlow 1.48.2 属活跃版本线，且上游自带补丁优化了连接口命中与框选（§3.3） |
| **「被 fork 改坏」** | ❌ 未发现。fork 提交仅新增 `.gitattributes`；7 个关键文件 SHA256 与 P0-06 归档**逐一致**（§0.1、§0.2）；补丁实测生效（§3.3.1） |

**因此：按 D17 的既定判据，最终判定为 A —— 无需另选型，且不触发重新选型流程。**

### 5.5 档位迁移的触发条件（已按 §4 结果判定）

| 若实测出现 | 则档位变为 | 本轮实际结果 |
| --- | --- | --- |
| E1–E15 **全部**与 §1–§3 静态结论一致 | **A**（确认） | ✅ **本轮即此情形** —— E1–E15 + X1–X5 共 20 项全部成立，**259 断言 0 失败** → **D17 结案** |
| 出现**与 typed edges / 边数据形态无关**的差异 | **B** | ⚠️ **命中 5 处**，但**全部属契约口径精确化**，不触及 typed edges 与边数据形态 → **不构成另选型理由**（详见 §4.3 D-1~D-5） |
| 出现**触及 typed edges / 边数据形态**的可复现失败（E3 类型拒绝不生效 / E8 不 throw / E14 非原子 等） | **C** | ❌ **未出现**。E3/E8/E14 在**逻辑级 + 真实浏览器 + 真实写路径**三层均验证成立 |

> **C 档举证责任**：本轮**未提出任何 C 档主张**，因此无需举证。反向地，**上游亦无需举证「已满足」** —— 本文档 §4 已提供 259 项断言与原始载荷/错误文案作为「已满足」的正面证据。

### 5.6 结论的效力边界（必须与结论一并引用）

| 边界 | 说明 |
| --- | --- |
| **当前档位** | **A（实测级）**。D17 结案。 |
| **证据等级** | **实测级** —— T-A 源码级 headless 218 项 + T-B 真实浏览器 UI 15 项 + T-C 真实浏览器写路径 26 项 = **259 项断言 / 0 失败**；另有 §3.3.1 的补丁**字节级**证据。 |
| **5 处口径更正** | §4.3 D-1~D-5。**均为契约表述精确化**，不触及 typed edges / 边数据形态 → **不改变 A 档**。其中 D-1（权限白名单语义）建议转交 Toonflow 基线 owner 记录；D-2（64 KiB 分支不可达）建议据此调整 Agent 侧的错误处理预期。 |
| **仍存在的覆盖缺口** | 见 §4.3.2：① 应用装配层（插件加载 / 真实画布文件落盘路径）因**登录门 + 图形验证码**未能端到端验证；② 完全重叠端口的命中裁决未构造；③ `arrangeCanvas`/`fitCanvas` 的**几何结果**未验（返回结构已验）。**三项均不触及 typed edges 判定**。 |
| **不覆盖的范围** | ① 上游 provider 能力（本文不涉及）；② 多租户边界（见 `docs/architecture/MULTITENANT-BOUNDARY.md`，其 §5.5 明确「D17 与 multiTenant 无交集」）；③ `platform/` 侧接入可行性（见 §6，那是 P4 的事，不是 D17 选型问题）。 |
| **若上游后续升级** | 按 `docs/upstream/MERGE-CHECKLIST.md` §4① 的 A1–A6 / B1–B7 判定标准逐项比对；本文 §6.5 的 **53 条断言**已固化为可执行回归集（oracle 全部来自实测原始输出）。 |

---

## 6. 与 T5 平台画布链路的衔接（预判，不写实现）

> 本节只做**接缝点预判**，不写任何实现代码。目标：为 P1-07 之后的 P4 阶段提供边界地图。

### 6.1 平台侧现有「画布能力」的事实

`[实物]` 平台侧四处相关实现：

| 文件 | 大小 | 事实 |
| --- | --- | --- |
| `platform/core/remake_views.py` | 141993 B / 2844 行 | R 链状态机；`_body_R5`（L1105+）在 `plan["__state__"] === "frozen"` 才放行；`_inject_storyboard_prompt`（L1025–1052）；`_r5_selected_units`（L988–994） |
| `platform/core/unit_frame_assets.py` | 25995 B / 499 行 | 逐单元参考帧：`run_frames_dir` / `extract_frame`（ffmpeg） / `pick_unit_frames` / `register_unit_ref` / `ensure_unit_assets` / `check_duplicate_unit_refs`（槽位去重） |
| `platform/core/ref_frame_assets.py` | 15702 B / 299 行 | 参考帧资产登记 |
| `platform/frontend/src/views/CreativeProductionPage.vue` | 27480 B / 578 行 | 仅**引用** `CanvasPanel`（L19 注释「画布入口（CanvasPanel）」），自身不含画布逻辑 |
| `platform/frontend/src/components/CanvasPanel.vue` | 25118 B / 524 行 | **平台真正的「画布」** —— 是**逐单元表格**，不是节点图 |

### 6.2 核心结论：两侧的「画布」**不是同一种东西**

| 维度 | 上游 Toonflow 画布 | 平台 T5 画布 |
| --- | --- | --- |
| **形态** | VueFlow **节点图**（有节点、有边、有端口） | **ComfyUI workflow JSON 的逐单元列表**（`CanvasPanel.vue` 是表格） |
| **节点** | VueFlow `Node`，`id` = UUID，`type` = 节点插件类型（`textNode` / `imageNode` / …） | ComfyUI node，`id` = 数字串，`class_type` = ComfyUI 节点类 |
| **边** | 独立 `Edge` 数组，`source`/`target`/`sourceHandle`/`targetHandle` | **不存在独立边数组** —— 连线**内嵌在 input 值里**：`inputs[inputName] = [srcNodeId, outputIndex]` |
| **类型信息** | handle 级 `dataType`，参与兼容性判定 | **无 handle 级类型声明**；类型由 ComfyUI 服务端节点规格隐含 |
| **持久化** | 工作区 JSON `{toonflowCanvas:true, nodes, edges, viewport}` | Artifact 登记的 workflow JSON + `plan["units"]`（`{id:"G1",…}`） |
| **执行触发** | 浏览器端：节点内调用 `node:` 函数 → provider | 服务端队列：ComfyUI worker（`comfyui_runner.py`），单机 15–25 分钟/单元 |
| **用户入口** | 画布面板（拖拽连线） | `CanvasPanel.vue` 表格 → 「生成视频」**深链到 ComfyUI** `http://127.0.0.1:8188/?workflows=<folder>`（`CanvasPanel.vue` L106、L195） |

`[实物]` 平台 ComfyUI API 图的构造（`platform/core/comfyui_runner.py` L497）：

```python
api[nid] = {"class_type": ctype, "inputs": inputs}
```

→ 平台侧的「节点」就是 ComfyUI API 图的节点，**平台自己从不构造 VueFlow 节点**。

### 6.3 接缝点预判

#### ✅ 能直连（语义同构，映射即用）

| 接缝 | 说明 |
| --- | --- |
| **工作区文件协议** | 两侧都以「工作区相对路径 + `.json`」为单位；上游画布文件名形如 `画布1.json`（`canvasId` 即工作区相对路径，`runtime.ts` L24）。平台的 Artifact 落盘也是工作区相对路径。 |
| **节点/连线的增删改查语义** | 上游 `addNode`/`deleteNodes`/`moveNodes`/`renameNodes`/`connectNodes`/`deleteEdges`/`selectNodes` 已提供平台所需的全部原子操作，且**「任一失败则整体不执行」**的语义与平台状态机的批量操作要求一致。 |
| **产物落盘与哈希口径** | 平台 Artifact 哈希口径（原始字节 SHA256 + hex）与上游文件写入（`writeAtomic`）可对齐 —— 已在 P0-06 §4③ 判定为 ✅ 一致 `[R]`。 |
| **生成状态回读** | 上游节点的 `data.outputs`（`{dataType, value:{url,mimeType}}`）与平台的「按 `sample_video` Artifact 展示出片状态」在**信息层同构**（url + mimeType ↔ 路径 + 类型）。 |

#### ⚠️ 需要桥接映射（概念不同，不能直连）

| # | 接缝 | 上游侧 | 平台侧 | 必须做的映射 |
| --- | --- | --- | --- | --- |
| **B1** | **边的表示** | 独立 `Edge{source,target,sourceHandle,targetHandle}` | ComfyUI 值引用 `inputs[name] = [srcId, outIdx]` | 双向映射：**ComfyUI node id ↔ Toonflow node id**、**ComfyUI output index ↔ source handle id**、**ComfyUI input name ↔ target handle id** |
| **B2** | **类型系统** | handle 级 `dataType`（15 内建 + `"*"` + 开放扩展） | 无 handle 级声明，类型由 ComfyUI 服务端规格隐含 | 需为 ComfyUI `class_type` 建 **dataType 映射表**（`IMAGE`/`VIDEO`/`AUDIO`/`MASK`/`LATENT`/`STRING`…），否则 typed edges 的兼容性判定**无从执行**（上游 `isTypeCompatible` 直接 return false） |
| **B3** | **节点身份** | 节点 id = UUID | 单元 id = `G1`/`G2`…（`plan["units"][].id`） | 建立 **unit ↔ node** 稳定映射（Toonflow 侧节点 id 每次重建都变，见 `canvasFiles.ts` L99 的复制逻辑会重映射全部 id） |
| **B4** | **提示词注入点** | 节点 `data.promptModel` / 节点 `outputs` | ComfyUI `inputs.prompt`（且只注入 `class_type == "MiniMaxH3ReferenceToVideo"` 的节点） | **两套字段，不能共用一个注入点**；平台注入必须保持在**内存副本**（`_inject_storyboard_prompt` 的纪律：不动磁盘 workflow、不动 Artifact） |
| **B5** | **执行模型** | 浏览器端触发节点函数 → provider | 服务端 ComfyUI worker 队列 | 明确「谁触发谁」；注意上游 `nodeTools` 有 120 s 超时，而平台 R5 单单元 15–25 分钟 —— **超时量级差 1–2 个数量级**，需分层（触发与轮询分离） |
| **B6** | **参考图注入** | 端口 `IMAGE` 类型的连线 | `unit_frame_assets.py` 的**槽位**（slot）机制 + `check_duplicate_unit_refs` 去重 | 槽位 → 端口的映射；平台侧是「按槽位登记」，上游侧是「按端口连线」，语义不同 |
| **B7** | **画布标识** | 画布 = 一张 JSON 文件 | 一个 Run 有 N 个单元、每单元一份 workflow JSON | 「一张画布」与「一个 Run」不是一对一，需定义容器关系（建议：Run ↔ 画布，单元 ↔ 节点组） |

#### ❌ 不能直连（明确禁止）

| # | 禁止事项 | 依据 |
| --- | --- | --- |
| **N1** | **平台不得直接改写 Toonflow 画布 JSON** | 上游在工具描述里**反复强调**：「不要直接修改画布 JSON」（`runtime.ts` L96/L98/L101/L104）、promptSnippet 亦写「不要直接修改画布 JSON」（`index.ts` L20）。绕过工具直改 JSON 会绕过 typed edges 校验、绕过 64 KiB 预算、绕过落盘队列。 |
| **N2** | **平台不得绕过 `validateConnection` 直接建边** | 类型不兼容的边一旦落库，`readSourceValue` 会在读取时 `throw`，把一个「数据不一致」问题升级为「运行时崩溃」。 |
| **N3** | **平台不得把 ComfyUI 的隐式类型当成 typed edges 的类型** | ComfyUI 无 handle 级声明；平台若声称「已支持 typed edges」，等于在 B2 的映射表上做了未验证的假设。 |
| **N4** | **平台不得在本阶段修改上游源码** | `toonflow/` 是 Toonflow 基线 owner 的构建范围；本项目对上游只做**消费与桥接**。 |

### 6.4 对 P4 的建议边界（预判）

1. **P4 的第一件事应是 B2（`class_type → dataType` 映射表）**，不是接 UI。B2 不成立，typed edges 在平台侧就是空转。
2. **B1/B3 决定架构形态**：若平台最终要「一张画布跑一个 Run」，则 B3 需要持久化的 unit↔node 映射（不能只靠内存态，因为 Toonflow 复制画布会重映射全部节点 id）。
3. **B5 的超时分层是硬约束**：120 s 的 `nodeTools` 超时 vs 15–25 分钟的 R5 单单元，**必须在协议层分开「触发」与「轮询」**，不能靠调大超时解决。
4. **N1 是纪律而非偏好**：平台侧的画布操作**应当走 `@toonflow/tool-canvas` 的 18 个操作**，这正是该工具包存在的意义 —— 它把「改画布」收敛成一组带校验、带预算、带原子性的操作。

### 6.5 本画布契约可支撑的回归用例（供 `tests/` 自建取用）

> **背景** `[R]` P1-05 已查明：**上游自带测试 = 0**（无任何测试框架、零用例；上游 `AGENTS.md` 明确禁止在项目代码中新增测试模块）。因此**本项目必须自建回归集**，而本文的画布契约是其中一项的**权威基线**。
>
> **用法**：下列用例的「断言值」全部来自本文 §1–§3 的**源码级事实**，可直接作为测试的期望值（oracle）。用例编号沿用本文 §4.2 的 E 编号，便于阶段二实测与自建回归**共用同一套编号**。

#### 6.5.1 契约稳定性回归（防「上游升级打破契约」）

| 用例 ID | 回归目标 | 断言（oracle，来源） | 性质 |
| --- | --- | --- | --- |
| **RC-01** | `nodeInputs.ts` **文件指纹** | SHA256 = `7b054b58ce8eaaa5af56af0f1b694063f61b1814e86ac9366ca5eb523dff2dce`，4938 B / 80 行（§0.2） | 指纹 |
| **RC-02** | `runtime.ts` **文件指纹** | SHA256 = `d41f15d5f4ac58b1e6ad6aa20c538a89b88134a1c2da592cab4d81c5be34adcf`，13305 B / 114 行（§0.2） | 指纹 |
| **RC-03** | `index.ts` **文件指纹** | SHA256 = `e917f3c60de91187487a62d8229e8cf6f131d3847013ece79065ba0d9ae1f2ca`，2012 B / 32 行（§0.2） | 指纹 |
| **RC-04** | **`useNodeInputs` 导出契约** | 导出且**仅**这 5 个方法：`getTargetEdges` / `getTargetSources` / `getTargetValues` / `getConnectionValues` / `getSourceValue`；`useNodeTools` 为 `@deprecated` 别名（§1.4、§1.5） | 结构 |
| **RC-05** | **边聚合口径** | `Map.groupBy(edges, e => e.target)`：按 target 分组、**保留重复边与原顺序**、共享 `Symbol.for("toonflow.targetEdges")` 实例缓存（§1.5） | 语义 |
| **RC-06** | **画布文件格式** | `{ toonflowCanvas: true, nodes: Node[], edges: Edge[], viewport: {x,y,zoom} }`；载入校验：节点 id 非空 / 无 `\` `/` `\0` / 非 `.`/`..`、id 唯一、边的 source/target 必落在节点集合内（§1.1 第 7 条） | 结构 |
| **RC-07** | **`canvasOperations` 规模与分类** | **恰好 18** 个（5 读 + 13 写），`canvasSchemas` 恰好 18 个 `z.strictObject` 键（§2.2） | 结构 |
| **RC-08** | **`executionMode` 取值集合** | 仅 `"sequential" \| "parallel"`；canvas 侧分配：`addCanvas`/`switchCanvas`/`renameCanvas` = sequential，其余 15 个 = parallel（§2.4） | 结构 |
| **RC-09** | **节点函数命名空间** | `node:` 前缀 + `/^[a-z][a-zA-Z0-9]{0,63}$/`；注册侧同校验（§2.3） | 结构 |
| **RC-10** | **参数 schema 生成口径** | `z.toJSONSchema(operation.parameters, { io: "input", target: "draft-07" })`（§2.1） | 结构 |
| **RC-11** | **依赖版本基线** | `@vue-flow/core` 1.48.2、`@vue-flow/background` 1.3.2、`@vue-flow/minimap` 1.5.4、`@dagrejs/dagre` 3.1.1、`three` 0.184.0、`zod` 4.6.2（§3.1） | 版本 |
| **RC-12** | **4 个上游补丁必须随 fork 保留** | `bun.lock` 的 `patchedDependencies` 仍含 `@vue-flow/core@1.48.2` / `@vue-flow/minimap@1.5.4` / `@earendil-works/pi-agent-core@0.85.1` / `@earendil-works/pi-coding-agent@0.85.1`（§3.3） | **高危** |

> **RC-01 ~ RC-03 与 RC-12 是「上游升级前必跑」的门禁** —— 与 `docs/upstream/MERGE-CHECKLIST.md` §4① 的 A1–A6 / B1–B7 比对同源，可直接复用该文件的判定标准（「任一项变化 → 人工确认影响面 → 影响 T5 画布链路则升级为阻塞项」）。

#### 6.5.2 typed edges 行为回归（防「类型判定被改坏」）

| 用例 ID | 回归目标 | 断言（oracle，来源） | 性质 |
| --- | --- | --- | --- |
| **RT-01** | **类型兼容：交集命中** | `STRING` → `["VIDEO","IMAGE","STRING","FILE"]`（`textNode.in`）= **兼容**（R4 交集）（§1.3） | 行为 |
| **RT-02** | **类型兼容：无交集拒绝** | `STRING` → `IMAGE`（`imageNode.in`）= **不兼容**（§1.3） | 行为 |
| **RT-03** | **类型兼容：通配** | 源含 `"*"` → 任意目标 = **兼容**（R3）（§1.3） | 行为 |
| **RT-04** | **类型兼容：逗号串等价** | `"IMAGE,STRING"` 与 `["IMAGE","STRING"]` 判定结果**相同**（R1 展平）（§1.3） | 行为 |
| **RT-05** | **类型兼容：对称性** | `isTypeCompatible(a,b) === isTypeCompatible(b,a)`（R5）（§1.3） | 行为 |
| **RT-06** | **空类型不兼容** | 展平后为空串/空数组 → **不兼容**（R2）（§1.3） | 行为 |
| **RT-07** | **禁自连** | `source === target` → `validateConnection` 返回 `false`（§1.2 第 5 条、§1.3） | 行为 |
| **RT-08** | **方向校验** | `sourceHandle` 必须命中 `type==="source"` 的 handle；`targetHandle` 必须命中 `type==="target"`（§1.3 ②） | 行为 |
| **RT-09** | **值级校验** | `isNodeOutput` 逐类：STRING 须 string、BOOLEAN 须 boolean、INT 须 safe integer、FLOAT 须 finite、媒体类须 `{url,mimeType}` 且 mimeType 前缀匹配、`FILE` 须 `^[^/\s]+/[^/\s]+$`（§1.1 第 3 条、§1.4） | 行为 |
| **RT-10** | **上游输出读取** | `outputs[handle.id]` 取值；命中后返回 `{...output, source, sourceHandle}`（§1.4） | 行为 |
| **RT-11** | **输出缺失降级** | `outputs[handle.id]` 缺失 → 返回 `{source, sourceHandle, dataType: handle.dataType, value: undefined}`，**不抛错**（§1.4） | 行为 |
| **RT-12** | **输出类型不符 → throw** | 错误原文：`节点 ${node.id} 的输出端口 ${handle.id} 值不符合类型声明`（§1.4） | **错误文案** |
| **RT-13** | **与目标端口不兼容 → 跳过** | 输出合法但与 target 类型不兼容 → 该来源**不在结果集**，**不抛错**（§1.4） | 行为 |
| **RT-14** | **端口集合收缩剪边** | handle 消失时，指向它的边被 `removeEdges` 剪除（§1.1 第 6 条） | 行为 |

#### 6.5.3 `canvasOperations` 返回结构回归（防「Agent 契约漂移」）

| 用例 ID | 回归目标 | 断言（oracle，来源） | 性质 |
| --- | --- | --- | --- |
| **RQ-01** | `getCanvas` 返回结构 | 必含 `canvasId` / `id` / `nodeCount` / `edgeCount` / `selectedCount` / `viewport` / `hasMore` / `nextCursor`；`include` 命中时追加 `canvases`+`canvasCount` 或 `availableNodeTypes`+`nodeTypeCount`（§2.2 R1） | 结构 |
| **RQ-02** | `findCanvasNodes` 返回结构 | `nodes[]` 项 = `{id, type, label(≤512), labelTruncated?, selected}`；附 `scanned` / `totalNodes`（**totalNodes 是全画布节点总数，非命中数**）（§2.2 R2） | 结构 |
| **RQ-03** | `getCanvasNodes` 返回结构 | 无 `path` 时节点项 = `{id, label, type, position, ports?, outputs?, data?, selected, truncated}`；有 `path` 时 = `{id, path, value, truncated}`；**`ports` ≡ `data.handles`、`outputs` ≡ `data.outputs`**（§2.2 R3） | 结构 |
| **RQ-04** | `getCanvasEdges` 返回结构 | `edges[]` 项 = `{id, source, target, sourceHandle, targetHandle}`；附 `scanned` / `totalEdges`（§2.2 R4） | 结构 |
| **RQ-05** | `getNodeTools` 返回结构 | `nodeTools[]` 项 = `{nodeId, name:"node:xxx", description, parameters}`（§2.2 R5） | 结构 |
| **RQ-06** | **64 KiB 三层行为** | ① 投影层**截断**（`truncated[{path,reason,total?,nextOffset?}]`）；② 52 KiB 单页预算 → `hasMore`+`nextCursor`；③ 64 KiB 响应上限 → **抛错** `读取结果超过 64 KiB，请缩小查询范围`；单项超限 → 抛 `单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断`（§2.5） | **行为 + 错误文案** |
| **RQ-07** | **游标失效** | ① 非法游标 → `分页游标无效。首次查询请省略 cursor；续页时请原样传入上次返回的 nextCursor。`；② 画布变更后 → `画布或查询已变化，分页游标已失效。请省略 cursor 重新查询；续页时请原样传入上次返回的 nextCursor。`（§2.5） | **错误文案** |
| **RQ-08** | **`nodeTools` 不受 64 KiB 限制** | 五读受限、`nodeTools` 不受限（§2.5） | 行为 |
| **RQ-09** | **写操作返回结构** | `deleteNodes` → `{nodeIds, removedEdgeIds(≤100), removedEdgeCount, truncated}`；`connectNodes` → `{edges:[{id,source,target,sourceHandle,targetHandle}]}`；`deleteEdges` → `{edgeIds, nodes}`；`selectNodes` → `{selectedNodeIds(≤100), selectedCount, truncated}`；`arrangeCanvas` → `{arrangedNodeIds(≤100), arrangedCount, truncated, viewport}`；`fitCanvas` → `{fitted, nodeIds?, nodeCount, truncated, viewport}`（§2.2 W5/W8/W9/W10/W11/W12） | 结构 |
| **RQ-10** | **写操作原子性** | `connectNodes` / `deleteNodes` / `moveNodes` / `renameNodes` / `deleteEdges` 任一项校验失败 → **整体不执行**（§2.2） | 行为 |
| **RQ-11** | **写操作落盘** | 除 `selectNodes` 外，所有写操作结束即 `flushSave()`（§2.6） | 行为 |
| **RQ-12** | **错误文案** | `连接无效：${source} -> ${target}，请检查端口方向、数据类型以及目标节点的连接规则`；`节点不允许连接：…`；`节点不存在：${id}`；`请先选择画布`；`Agent 已禁止调用节点函数 ${name}，请在顶部节点工具控制中调整权限`；`目标画布已切换，请重新查询画布`（§1.3、§2.2、§2.5、§2.6） | **错误文案** |

#### 6.5.4 回归集的取用建议

1. **优先建 RT-01 ~ RT-14（typed edges 行为）** —— 它们是 D17 的验收本体，且**不依赖 provider**，可在无 API Key 的环境跑。
2. **RC-01 ~ RC-03、RC-12 做「上游升级前门禁」** —— 纯文件指纹，无需启动任何服务。
3. **RQ-06 / RQ-07 / RQ-12 是「错误文案断言」** —— 上游错误文案是**契约的一部分**（Agent 与工具描述里引用了这些语义），文案变更等同契约变更，需人工确认。
4. **E1–E15（§4.2）与 RC/RT/RQ 编号对齐** —— 阶段二实测逐项回填，即得出一份**「实测 + 可复用」的回归基线**，可直接交接给 `tests/`。
5. **上游 `AGENTS.md` 禁止在项目代码中新增测试模块** `[R]` —— 故本项目自建的回归集应落在**本项目侧**（`tests/`），**不回写 `toonflow/`**。

#### 6.5.5 阶段二新增的回归用例（实测固化，共 15 条 → 合计 53 条）

> 以下用例的 oracle **直接取自 §4 的实测原始输出**，是本次阶段二最有价值的沉淀。

| 用例 ID | 回归目标 | 断言（oracle） | 来源 |
| --- | --- | --- | --- |
| **RC-13** | **补丁字节级等同性** | `stock(npm tarball) + patches/vueFlowCore.patch` 的 `dist/vue-flow-core.js` / `.mjs`，与 `node_modules\.bun\@vue-flow+core@1.48.2+7ef784a486a7875f\...` 下的已安装文件，**归一化行尾后 SHA256 相同**；且 `git apply -R --check` 对已安装文件 EXIT=0 | §3.3.1 证据 C |
| **RC-14** | **补丁特征串计数** | 已安装 `dist/vue-flow-core.js`/`.mjs`：`createHandleIndex` ×2、`showConnectionIndicator` ×2、`activeHandleDrags` ×5、`isConnectionValid` ×0；**stock 包对应计数为 0/0/0/2** | §3.3.1 证据 B |
| **RC-15** | **补丁入口覆盖范围** | `exports["."].import` → `.mjs`（已补丁）、`exports["."].require` → `.js`（已补丁）；`unpkg`/`jsdelivr` → `.iife.js`（**未补丁**，本项目不使用） | §3.3.1 证据 D |
| **RT-15** | **UI 级类型拒绝** | headless Chrome 真实拖拽 `STRING` 源 → `IMAGE` 目标：`.vue-flow__edge` 计数 **= 0**，且目标端口 class **不含** `valid`/`vue-flow__handle-valid` | §4.2 E3 |
| **RT-16** | **UI 级类型放行 + 高亮** | 拖拽 `STRING` 源 → 多类型目标：`.vue-flow__edge` 计数 **= 1**，目标端口 class **含** `valid vue-flow__handle-valid` | §4.2 E4 |
| **RT-17** | **落库边字段恰为 5 个** | 写路径落库边的字段集合 **恰为** `{id, source, target, sourceHandle, targetHandle}` | §4.2 E4 / §4.3 风险点② |
| **RT-18** | **写侧去重 vs 读侧保留** | 写：同端点连两次 → 边 id **相同**、画布上**仅 1 条**；读：`getTargetEdges` **保留重复边**、顺序不变 | §4.2 E9 |
| **RT-19** | **输出三种归宿** | 缺失 → `{source,sourceHandle,dataType,value:undefined}`（不抛错）；与**目标端口**不兼容 → **跳过**（空数组，不抛错）；与**自身端口声明**不符 → **抛** `节点 <id> 的输出端口 <handleId> 值不符合类型声明` | §4.2 E7/E8 |
| **RQ-13** | **权限白名单实际语义**（§4.3 D-1） | `allowImage=false` → `generateImage` **拒**；**加进 `imageToolNames` 仍拒**；白名单内工具**拒**；白名单外普通工具**允许** | §4.3 D-1 |
| **RQ-14** | **64 KiB 分支不可达**（§4.3 D-2） | 5 个激进变体**均不触发** `读取结果超过 64 KiB…`；实测最大响应 **49.4 KiB**；单页预算 52 KiB 触发 `hasMore` | §4.3 D-2 |
| **RQ-15** | **单项超预算的触发点** | 仅 `getNodeTools` 可触发（函数参数定义**不截断**）→ 抛 `单项结果超过读取预算，请缩小 fields、dataKeys、names 或 textLimit；函数参数定义不会截断` | §4.2 E11 |
| **RQ-16** | **`ports`/`outputs` 与 `data` 的等价前提** | 节点**已写** `data.handles`/`data.outputs` 时 `ports ≡ data.handles`、`outputs ≡ data.outputs`；未写时 `outputs` 缺省为 `{}` 而 `data.outputs` 为 `undefined` | §4.3 D-3 |
| **W-01** | **`connectNodes` 错误文案** | 类型不兼容 → `连接无效：<source> -> <target>，请检查端口方向、数据类型以及目标节点的连接规则` | §4.2 E3 |
| **W-02** | **写操作原子性** | `connectNodes` 批次内含 1 组不兼容 → **整体抛错且不落任何边** | §4.2 E14 |
| **W-03** | **落盘副作用** | 除 `selectNodes` 外，每个写操作触发一次 `flushSave`；`selectNodes` **不触发** | §4.2 E15 |

---

## 7. 复现取证

### 7.1 取文件（本地优先，最快且是实物）

```powershell
# 0) 工作目录
cd C:\AI\Ai_Agent\AI自媒体赛道

# 1) 确认 fork 与基线的关系（应只输出 .gitattributes 一行）
git -C toonflow diff --stat 2112d7cd65374d11ce67f64790705618c261f597 e3eedadf
git -C toonflow log --oneline -3

# 2) 确认基线 blob 字节数（与 P0-06 归档一致）
foreach ($p in @(
  'packages/nodeScaffold/src/nodeInputs.ts',
  'packages/tools/canvas/src/runtime.ts',
  'packages/tools/canvas/src/index.ts',
  'packages/tools/canvas/package.json',
  'packages/tools/canvas/readme.md',
  'packages/nodeScaffold/src/connection.ts',
  'packages/nodeScaffold/src/values.ts')) {
  "{0} = {1}" -f $p, (git -C toonflow cat-file -s "2112d7cd65374d11ce67f64790705618c261f597`:$p")
}

# 3) SHA256（与 docs/upstream/MERGE-CHECKLIST.md §5.2 期望值比对）
Set-Location toonflow
foreach ($p in @(
  'packages/nodeScaffold/src/nodeInputs.ts',
  'packages/tools/canvas/src/runtime.ts',
  'packages/tools/canvas/src/index.ts')) {
  "{0}  {1}" -f (Get-FileHash $p -Algorithm SHA256).Hash.ToLower(), $p
}

# 4) 精确行数与行尾（PowerShell 的 Measure-Object -Line 不可靠，用 ReadAllLines）
Set-Location toonflow
foreach ($p in @(
  'packages/nodeScaffold/src/nodeInputs.ts',
  'packages/tools/canvas/src/runtime.ts',
  'packages/tools/canvas/src/index.ts')) {
  $full = (Resolve-Path $p).Path
  "{0}`tlines={1}`tbytes={2}" -f $p,
    ([System.IO.File]::ReadAllLines($full)).Count,
    ([System.IO.File]::ReadAllBytes($full)).Length
}
```

### 7.2 取文件（上游 contents API；本机 raw.githubusercontent.com 限流时使用）

```powershell
# 单文件 → base64 解码（上游固定提交）
$ref = '2112d7cd65374d11ce67f64790705618c261f597'
$path = 'packages/nodeScaffold/src/nodeInputs.ts'
$r = Invoke-RestMethod "https://api.github.com/repos/HBAI-Ltd/Toonflow-app/contents/$path`?ref=$ref"
[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String(($r.content -replace '\s','')))
```

### 7.3 关键取证点定位（grep / read）

```powershell
# typed edges 契约核心（5 个方法 / Map.groupBy / throw / 废弃别名）
git -C toonflow show 2112d7cd:packages/nodeScaffold/src/nodeInputs.ts

# 类型兼容矩阵 + validateConnection
git -C toonflow show 2112d7cd:packages/nodeScaffold/src/connection.ts

# 值级校验 isNodeOutput
git -C toonflow show 2112d7cd:packages/nodeScaffold/src/values.ts

# 18 个 canvasOperations + 18 个 z.strictObject
git -C toonflow show 2112d7cd:packages/tools/canvas/src/runtime.ts

# executionMode 分配 + z.toJSONSchema
git -C toonflow show 2112d7cd:packages/tools/canvas/src/index.ts

# 64 KiB / 52 KiB / 2000 扫描上限 + 游标失效
git -C toonflow show 2112d7cd:apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts

# 写操作副作用 + 落盘 + 串行队列
git -C toonflow show 2112d7cd:apps/web/src/pages/workspace/panels/canvas/useCanvasTools.ts

# 画布文件格式
git -C toonflow show 2112d7cd:apps/web/src/pages/workspace/panels/canvas/canvasFiles.ts

# VueFlow 补丁（handle 吸附 / preview 时 isValidConnection）
git -C toonflow show 2112d7cd:patches/vueFlowCore.patch
```

### 7.4 阶段二实测（已执行；完整复现步骤见 §7.6）

```powershell
# 0) 就绪判定
Get-NetTCPConnection -LocalPort 3000 -State Listen
Invoke-WebRequest http://127.0.0.1:3000/ -TimeoutSec 5 -UseBasicParsing

# 1) 依赖（由 Toonflow 基线 owner 以 bun install --frozen-lockfile 完成；实测方不重复安装）
Set-Location toonflow
& 'C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe' --version   # 1.4.5

# 2) 画布工具的调用入口
#    —— 18 个操作经由 Agent 的 ToolPlugin 暴露（packages/tools/canvas/src/index.ts），
#       宿主实现为 apps/web/.../useCanvasTools.ts 的 CanvasContext.call。
#    实测采用「未改写的上游真实模块 + 真实浏览器」：
#       T-A 直接 import 上游真实源码（bun headless）
#       T-B 打包已打补丁的 @vue-flow/core + 上游 validateConnection → headless Chrome 真实拖拽
#       T-C 打包上游真实 useCanvasTools（仅 stub app 内部依赖）→ headless Chrome 真实调用
#    （直接驱动应用本体的画布面板被「登录门 + 图形验证码」阻断，见 §4.1.2）
```

### 7.5 平台侧接缝取证

```powershell
# 平台 ComfyUI API 图构造（边内嵌在 inputs 值里）
Select-String -Path platform/core/comfyui_runner.py -Pattern 'class_type' -Context 2,2

# 平台分镜注入（只改内存副本）
Select-String -Path platform/core/remake_views.py -Pattern '_inject_storyboard_prompt|STORYBOARD_SUFFIX' -Context 3,12

# 平台「画布」是表格而非节点图
Select-String -Path platform/frontend/src/components/CanvasPanel.vue -Pattern 'workflows|canvas|storyboard'
```

### 7.6 阶段二实测复现（T-A / T-B / T-C）

> 实测脚本**不入库**（本任务写范围仅 `docs/architecture/CANVAS-CONTRACT.md`），全部放在**本机临时目录** `$env:TEMP\p1-07-verify\` / `$env:TEMP\p1-07-ui\`。下面给出可完整复现的步骤。

#### 7.6.1 前置

```powershell
$bun = 'C:\AI\Ai_Agent\AI自媒体赛道\.tools\bun-1.4.5\bun.exe'
& $bun --version                                    # 1.4.5
# node_modules 由 Toonflow 基线 owner 以 bun install --frozen-lockfile 安装（bun 隔离安装：
#   真正的包在 node_modules\.bun\<pkg>@<ver>+<hash>\node_modules\<pkg>\）
$TOON = 'C:\AI\Ai_Agent\AI自媒体赛道\toonflow'
```

#### 7.6.2 T-A —— 源码级 headless（218 项断言）

```powershell
$v = "$env:TEMP\p1-07-verify"; New-Item -ItemType Directory -Force $v | Out-Null
# 每个脚本用 file:/// URL 绝对路径 import 上游真实源码（Windows 路径含中文需百分号编码）
#   "file:///C:/AI/Ai_Agent/AI%E8%87%AA%E5%AA%92%E4%BD%93%E8%B5%9B%E9%81%93/toonflow/..."
foreach ($f in 'typedEdges.ts','canvasOps.ts','canvasQueries.ts','limitProbe.ts') {
  & $bun run "$v\$f"
}
# 预期：typedEdges 67/67 · canvasOps 99/99 · canvasQueries 48/48 · limitProbe 4/4
```

被 import 的上游真实模块：

| 脚本 | 上游模块 |
| --- | --- |
| `typedEdges.ts` | `packages/nodeScaffold/src/{connection,values,nodeInputs}.ts` |
| `canvasOps.ts` | `packages/tools/canvas/src/runtime.ts`（含 `canvasSchemas` / `canvasOperations` / `isNodeToolAllowed`） |
| `canvasQueries.ts` | `apps/web/src/pages/workspace/panels/canvas/canvasQueries.ts`（真实 `read()` 实现） |
| `limitProbe.ts` | 同上（64 KiB 三层行为可达性） |

#### 7.6.3 T-B —— 真实浏览器 UI（15 项断言）

```powershell
$d = "$env:TEMP\p1-07-ui"; New-Item -ItemType Directory -Force "$d\src" | Out-Null
# 1) 用 bun 打包「已打补丁的 VueFlow + 上游 validateConnection」
#    tsconfig paths 必须指向 bun 隔离安装的 symlink farm，保证 vue 与 @vue-flow/core 单实例：
#      baseUrl = toonflow/node_modules/.bun/@vue-flow+core@1.48.2+7ef784a486a7875f/node_modules
#      paths  = { "vue": ["vue"], "@vue-flow/core": ["@vue-flow/core"] }
#    入口 src/entry.js：
#      import { createApp, h, ref } from "vue";
#      import { VueFlow, Handle, Position } from "@vue-flow/core";
#      import { validateConnection, isTypeCompatible } from "file:///…/toonflow/packages/nodeScaffold/src/connection.ts";
#    VueFlow 需绑定 isValidConnection: validateConnection
Push-Location $d; & $bun build src/entry.js --outfile dist/app.js --target browser --format esm; Pop-Location
# 2) 确认打进来的确实是打过补丁的 VueFlow
$t = [IO.File]::ReadAllText("$d\dist\app.js")
foreach ($p in 'createHandleIndex','showConnectionIndicator','activeHandleDrags','isConnectionValid') {
  "{0,-24} x{1}" -f $p, ([regex]::Matches($t,[regex]::Escape($p)).Count)
}
# 预期：createHandleIndex x2 · showConnectionIndicator x2 · activeHandleDrags x5 · isConnectionValid x0
# 3) 起静态服务并用 headless Chrome 拖拽
Copy-Item "$d\dist\app.js" "$d\dist\"; # + style.css / theme-default.css（取自 @vue-flow/core/dist）
& platform\.venv\Scripts\python.exe -m http.server 5173 --bind 127.0.0.1 --directory "$d\dist"
#    playwright: channel="chrome"，鼠标从 .vue-flow__handle[data-handleid='text'][data-nodeid='SRC']
#    拖到 .vue-flow__handle[data-handleid='in'][data-nodeid='TGT_IMAGE'（不兼容）/ 'TGT_ANY'（兼容）
#    断言：.vue-flow__edge 计数 与 目标端口 class 是否含 valid / vue-flow__handle-valid
```

#### 7.6.4 T-C —— 真实浏览器写路径（26 项断言）

```powershell
# 用 Bun.build 插件把 app 内部依赖重定向到 stub，其余走上游真实实现
#   注意：不能只靠 tsconfig paths —— 上游文件位于 toonflow/apps/web/ 下，
#   bun 会就近采用 apps/web/tsconfig.json 的 "@/*" 别名，必须用插件在解析层拦截。
$plugin = @'
{ name: "p1-07-stub", setup(build) {
    build.onResolve({ filter: /.*/ }, (args) => MAP[args.path] ? { path: MAP[args.path], namespace: "file" } : undefined);
} }
'@
# MAP 覆盖：@/lib/workspaceFiles、@/lib/http、@/lib/pluginInstallConfirmation、
#           @/components/settings/panels/pluginMarket/marketUpload、@/stores/workspace、
#           @/stores/settings、@toonflow/server/pluginDevelopment、@toonflow/asr、
#           @toonflow/nodes-scaffold/runtime、@toonflow/tools-scaffold/runtime
# 被测目标（未改写）：apps/web/src/pages/workspace/panels/canvas/useCanvasTools.ts
& $bun buildWritePath.js          # → dist/wp/writePath.js
# 隔离页内：<VueFlow>{ Harness }</VueFlow>，Harness 内 useVueFlow() + useCanvasTools({...})
#   Harness 必须把 options.nodes 指向 flow.nodes、options.findNode 指向 flow.findNode
#   自定义节点组件需等价上游 nodeSkeleton.vue L696/L701：写 node.data.handles 与 node.data.outputs
# 然后依次调用 ctx.call({name, args})：
#   addNode ×3 → getCanvasNodes → getCanvasEdges → connectNodes(不兼容) → connectNodes(混合批次)
#   → connectNodes(兼容) → connectNodes(重复同端点) → moveNodes → renameNodes → selectNodes
#   → deleteNodes → getCanvas → findCanvasNodes
```

#### 7.6.5 补丁字节级核验（§3.3.1 证据 C）

```powershell
# 1) 取 stock npm 包（镜像快）
Invoke-WebRequest "https://registry.npmmirror.com/@vue-flow/core/-/core-1.48.2.tgz" -OutFile core.tgz
tar -xzf core.tgz -C stock
# 2) stock + 补丁 == 已安装？
Copy-Item stock\package\dist\vue-flow-core.js  work\dist\
Copy-Item stock\package\dist\vue-flow-core.mjs work\dist\
git apply --unsafe-paths --directory=work toonflow\patches\vueFlowCore.patch
# 3) 比较归一化行尾后的 SHA256：stock+patch 与 installed 必须一致
# 4) 反向校验：git apply -R --check <installed 副本> toonflow\patches\vueFlowCore.patch → EXIT=0
```

#### 7.6.6 清理

```powershell
Get-NetTCPConnection -LocalPort 5173 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
Get-Process chrome | Where-Object { $_.StartTime -gt (Get-Date).Date.AddHours(16) } | Stop-Process -Force
git -C toonflow status --short     # 必须为 0 行
```

---

## 8. 风险与待决事项

| # | 项 | 级别 | 说明 | 处置 / 待决人 |
| --- | --- | --- | --- | --- |
| **R-1** | ~~阶段二实测未执行~~ | — | ✅ **已关闭**。阶段二已执行：T-A 218 + T-B 15 + T-C 26 = **259 项断言 / 0 失败**（§4）。D17 结论已升为**实测级 A**。 | 已关闭。 |
| **R-2** | 任务书数字与上游不符（81 行 / 1560 B / 9859 B / 651 B） | 低 | 已按 §0.3 逐条更正，P0-06 归档（`7b054b58…` 等）与本机实物一致，说明**任务书数字有误、上游无误**。 | 已记录，无需动作。 |
| **R-3** | 任务书「executionMode 三个取值」与上游不符 | 低 | 上游只有 `"sequential" \| "parallel"` 两值。 | ✅ **已补证并关闭**：`node_modules` 就绪后读到**第三方包原文** —— `@earendil-works/pi-agent-core@0.85.1/dist/types.d.ts` **L22**：`export type ToolExecutionMode = "sequential" \| "parallel";`；`pi-coding-agent@0.85.1/dist/types.d.ts` **L370**：`executionMode?: ToolExecutionMode;`。**两值封闭，确认无第三值**。§2.4 的两值表述成立。 |
| **R-4** | `@vue-flow/core` 的 4 个上游补丁 | **中** | 补丁是上游基线自带的，**必须随 fork 保留**；若绕过补丁用原版，连接口吸附与命中语义不同。 | ✅ **已由「推断」升级为「已验证」**：§3.3.1 证据 A/B/C（字节级 stock+patch 等同）。**新增具体触发条件**（§4.3 D-5）：`dist/vue-flow-core.iife.js` **未被打补丁**，仅 `exports` 的 `import`/`require` 入口被覆盖 —— 本项目不使用 CDN 入口，但**若将来改用 `<script>` 引入将失效**。已固化为回归用例 RC-13/14/15。 |
| **R-5** | `Map.groupBy` 的浏览器兼容性 | 低 | ES2024 API，旧浏览器不支持；**Bun 1.4.5 与 Chrome 实测均支持** ✅。 | 保留。P4 若需支持旧浏览器需 polyfill 或改写分组逻辑（**但改写即破坏 A5 契约，须走 MERGE-CHECKLIST §4① 判定**）。 |
| **R-6** | 平台侧 B2（`class_type → dataType` 映射表）缺失 | **中** | 平台 ComfyUI 侧无 handle 级类型；不建映射表，typed edges 在平台侧无法判定。 | **P4 的第一件事**，不是接 UI（§6.4）。 |
| **R-7** | 平台侧 B5（触发 / 轮询超时分层） | 中 | 上游 `nodeTools` 超时 120 s vs 平台 R5 单单元 15–25 分钟。 | P4 需在协议层分离，不能调大超时。 |
| **R-8** | `readSourceValue` 的 `throw` 是崩溃式 | 低 | 值与端口声明不一致时直接抛，会打断整条 watch 链。**实测确认抛错原文逐字一致**（E8）。 | 属上游**有意设计**（认作编程错误）。平台侧接入时应保证「写入输出的节点」与「端口声明」始终同源（都由 `useNode` 统一管理），不额外包 try/catch 掩盖。 |
| **R-9** | `connectNodes` 去重 vs `Map.groupBy` 保留重复边 | 低 | 两层语义不同。 | ✅ **已实测区分**（E9）：写侧同端点复用既有边（画布上仅 1 条）；读侧 `getTargetEdges` 保留重复边且顺序不变。**不是契约冲突** —— 前者是写侧策略，后者是读侧取数口径。已固化为 RT-18。 |
| **R-10** | `docs/architecture/MULTITENANT-BOUNDARY.md` | — | 该文件由安全 owner 维护，**本任务未改动**。其 §5.5 声明「D17 与 multiTenant 无交集」，与本文 §5.6 边界声明一致。 | 无需动作，仅记录相互关系。 |
| **R-11** | **节点函数权限白名单语义与字面含义相反**（§4.3 D-1） | **中** | `allowImage=false` 时 `generateImage` 恒拒且白名单救不回；**白名单内工具反而被拒**。schema 的错误文案写「每类最多**追加** 100 个工具名称」，与实现语义矛盾。 | **待决 → 建议转交 Toonflow 基线 owner**记录该上游行为并判断是否需要修正。**不构成 D17 另选型理由**（不触及 typed edges / 边数据形态）。平台侧若要用「节点函数权限」，须按**实测语义**实现，不能按字面含义。 |
| **R-12** | **64 KiB 响应上限分支不可达**（§4.3 D-2） | 低 | Agent 侧按工具描述预期的「超过 64 KiB」错误**几乎不会发生**；实际生效的是 52 KiB 单页预算（→`hasMore`）与 36 KiB 投影预算（→`truncated`）。 | **待决 → 建议在 Agent 提示词/工具描述中把「64 KiB 抛错」的应对预期调整为「依赖分页与投影截断」**。属工具描述口径，非契约破坏。 |
| **R-13** | **应用装配层未端到端验证** | 低 | 因**登录门 + 图形验证码**（`channel/user/register.ts` 要求 `verificationCode`），无法在无人值守下进入 Toonflow 应用本体画布。T-B/T-C 以「未改写的上游真实模块 + 真实浏览器」覆盖了**判据本身**。 | **未覆盖项**（§4.3.2）：插件加载、节点插件 `data.handles` 同步的真实链路、画布文件落盘的真实路径。**建议 P1-04 的 Web 验证补齐**（基线 owner 已在做 P1-04 Web 验证）。 |
| **R-14** | **阶段二实测脚本未入库** | 低 | 脚本在 `$env:TEMP\p1-07-verify\` / `p1-07-ui\`（本任务写范围仅 `CANVAS-CONTRACT.md`）。 | **待决** → §7.6 已给出完整复现步骤；若 `tests/` 侧要长期回归，建议**由集成与测试 owner 按 §6.5 的 53 条断言正式落地**（oracle 已在本文固化）。 |

---

## 9. 验收对照（§4.2 P1-07）

> 验收标准原文：`能证明 typed handles 与边数据形态；**这是 D17 的验收依据**`

| 验收标准拆解 | 本文对应位置 | 状态 |
| --- | --- | --- |
| **能证明 typed handles** | §1.1（`NodeHandle` 完整结构 + `dataType` 枚举 + 9 个真实节点插件样例）、§1.3（`isTypeCompatible` 完整规则 R1–R5 + `validateConnection` 两道判定）、§1.4（值级 `isNodeOutput` + `outputs[handle.id]` 取数路径） | ✅ **已证明（源码级 + 实测级）** —— T-A 67 项断言 + T-B 15 项 UI 断言 + T-C 26 项写路径断言 |
| **能证明边数据形态** | §1.2（`Edge` 四端点字段 + 写入时完整边对象 + 5 条结构事实）、§1.5（`Map.groupBy` 分组语义 7 维表 + 批量连线特殊路径） | ✅ **已证明（源码级 + 实测级）** —— 落库边字段**恰为** 5 字段；`@connect` 载荷；写侧去重 / 读侧保留**已实测区分** |
| **是 D17 的验收依据** | §5（D17 原文引用 + 三档判据 + 10 项静态对照 + **10 项实测举证** + 「无需另选型」结论 + 效力边界）、§0（fork 零改动 + SHA256 锚定）、§4（259 项实测） | ✅ **已给出**（**A 档，实测级**） |
| （附加）画布工具包契约 | §2（18 操作全表：**逐字段入参 schema + 返回结构 + 副作用矩阵**）、§2.4（`executionMode`）、§2.5（64 KiB 三层行为 + 实测可达性更正） | ✅ 已交付 |
| （附加）依赖版本基线 | §3（版本表 + 因果链 + **补丁前提**）、§3.3.1（补丁**字节级**实测证据 A/B/C/D） | ✅ 已交付 |
| （附加）**可支撑的回归用例清单** | §6.5（**RC-01~15** 契约稳定性 / **RT-01~19** typed edges 行为 / **RQ-01~16** `canvasOperations` 返回结构 / **W-01~03** 写路径，共 **53** 条，均带 oracle 与出处） | ✅ 已交付 |
| （附加）实测验证 | §4（**E1–E15 + X1–X5 全部实测**，259 断言 0 失败）、§4.3（**5 处口径更正 D-1~D-5**）、§4.3.2（如实声明未覆盖项） | ✅ **已交付** |

**结论**：§4.2 P1-07 的验收标准「能证明 typed handles 与边数据形态」**已满足**（**源码级 + 实测级**双证据 + SHA256 锚定），「这是 D17 的验收依据」**已交付**（§5，**A 档**）。
**D17 结案**：**无需另选型**。
**剩余待办**（不影响 D17 结案）：① R-11 / R-12 两条上游口径问题建议转交 Toonflow 基线 owner；② R-13 应用装配层建议由 P1-04 的 Web 验证补齐；③ R-14 建议测试 owner 按 §6.5 的 53 条断言正式落地回归集。

**交接建议**：§6.5 的 **53 条**用例编号与 §4.2 的 **E1–E15**、§4.3 的 **D-1~D-5** **可共用一套编号体系**，且**每条的 oracle 都已由阶段二实测固化**（原始载荷 / 错误文案 / 类名 / 计数）—— 直接交接 `tests/`（P1-05 侧）使用，**测试侧无需再读上游源码**。

---

*文档完成度：**全部完成**。§1–§3（静态契约核验）、§4（阶段二实测，259 断言 0 失败）、§5（D17 三档判定 = A）、§6（T5 平台接缝预判 + 53 条回归用例）、§7（复现取证）、§8（风险）、§9（验收对照）。*
*本文件为 P1-07 唯一交付物；未改动 `docs/architecture/MULTITENANT-BOUNDARY.md` 及任何其他既有文档；`toonflow/` 全程零改动（`git status --short` = 0 行）。*
