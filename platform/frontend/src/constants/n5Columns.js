/**
 * N5「派生指标与候选清单」候选表列定义。
 *
 * 单独成文件（不是放在组件的 `<script setup>` 里）有两个原因：
 *   ① `<script setup>` 不允许 `export`，列定义没法被单测直接引用；
 *   ② 列定义是**契约**——它决定了弹层表格展示哪些 CSV 原始字段，
 *      独立成常量后可以被前端测试与后端 CSV 列集交叉核对。
 *
 * 字段来源：`{batch}_n5_candidates.csv` 的**原始列**（后端只读透传，前端不重排不重算）。
 * 完整 21 列请走交付物下载或行级预览。
 *
 * `link: true` 的列用 `<template #default>` 渲染成可点链接（需 row 作用域），
 * 其余列按 prop 直接渲染。
 */
export const CANDIDATE_COLS = [
  { prop: '状态标记', label: '状态标记', width: 140 },
  { prop: '入选依据', label: '入选依据', width: 300 },
  { prop: 'aweme_id', label: '内容 ID', width: 170 },
  { prop: 'title', label: '标题', width: 280 },
  { prop: 'like_count', label: '点赞', width: 100 },
  { prop: 'hit_multiple', label: '爆款倍数', width: 110 },
  { prop: '分组', label: '来源分组', width: 180 },
  // 作品链接：CSV 原始行的 aweme_url（抖音作品详情页，不经 CDN、长期有效）
  { prop: 'aweme_url', label: '作品链接', width: 110, link: true },
]

/** 普通列（按 prop 直接渲染） */
export const CANDIDATE_PLAIN_COLS = CANDIDATE_COLS.filter((c) => !c.link)
/** 链接列（需 row 作用域，用 WorkLinkCell 渲染） */
export const CANDIDATE_LINK_COLS = CANDIDATE_COLS.filter((c) => c.link)
