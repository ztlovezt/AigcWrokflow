# 样例：镜头简报（document 类条目）

> **这是 P2-03 ContextManifest 的演示样例，不是真实业务数据。**
> 它存在的唯一目的：让 `docs/contract/_verify/context_manifest.py` 的
> `build` / `verify` 流程可以**端到端跑通**，且 `source_ref` 指向一个真实存在的文件。

## 本镜信息

| 项 | 值 |
| --- | --- |
| shot_id | `S-001` |
| 时长 / fps / 画幅 | 5s / 24fps / 1920×1080 |
| 场景 | 夜雨街道，霓虹反光 |
| 运镜 | 中景推入 |

## 创作意图

- 主体在画面右侧三分之一，湿地面反射霓虹作为视觉锚点。
- 雨丝方向由左上向右下，与推入方向形成轻微对冲。

## 负面提示

`低清, 变形`

## 引用

- 角色资产：`asset:character-a@sha`
- 光照技能：`skill:07-F@2.1.0`
- 方法论知识：`knowledge:script-method@2026-11`
